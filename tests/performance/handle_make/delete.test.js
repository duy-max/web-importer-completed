import { formatVuInfo, getAccountForVU, log, isSuccessStatus } from "../lib/helper.js";
import { getTokenForAccount, clearTokenForAccount, getLastLoginResponse } from "../lib/token-management.js";
import { deleteDraft, getFunctionMake, cloneDraft } from "../lib/api-functions.js";
import { globalConfig } from "../config.js";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import exec from "k6/execution";

// === METRICS ===
const opSuccessRate = new Rate("delete_success_rate");
const opTotalTime = new Trend("delete_total_time");

// === MAIN ===
export default function deleteTestFunction() {
  const accounts = globalConfig.accountData;
  if (!accounts || accounts.length === 0) {
    sleep(1);
    return;
  }

  const currentAccount = getAccountForVU(accounts, __VU);
  const { vuInfo, iterInfo } = formatVuInfo(__VU, exec.scenario.iterationInTest);

  // Chọn test data ổn định theo VU/iteration
  const idx = (exec.scenario.iterationInTest + __VU) % globalConfig.BMW_TEST_DATA.length;
  const { makeName, functionName } = globalConfig.BMW_TEST_DATA[idx];

  let res = { status: 0, body: "UNINITIALIZED", headers: {} };
  let lastRequest = null;
  let totalTime = 0;

  // 1) Lấy token
  const t1 = Date.now();
  let token = getTokenForAccount(currentAccount);
  totalTime += Date.now() - t1;

  if (!token) {
    const loginResponse = getLastLoginResponse(currentAccount);
    if (loginResponse) {
      res = loginResponse.res || { status: 0, body: "Unknown login failure", headers: {} };
      lastRequest = loginResponse.lastRequest;
    } else {
      res = { status: 0, body: "Cannot obtain token for this account", headers: {} };
    }
    console.log(`${vuInfo} ${iterInfo} | Account: ${currentAccount.identifier} | Login FAILED: ${res.status} | Total: ${totalTime.toFixed(2)}ms`);
  } else {
    // 2) Gọi getFunctionMake để lấy 2 items đầu tiên
    const t2 = Date.now();
    const getFuncResult = getFunctionMake(globalConfig.BASE_URL, token, functionName, getMakeEnmByName(makeName));
    res = getFuncResult.res;
    lastRequest = getFuncResult.lastRequest;
    totalTime += Date.now() - t2;

    // Retry nếu 401
    if (res.status === 401) {
      log(`${vuInfo} ${iterInfo} | Token expired at getFunctionMake -> re-login`);
      clearTokenForAccount(currentAccount);
      
      const tRe1 = Date.now();
      token = getTokenForAccount(currentAccount);
      totalTime += Date.now() - tRe1;

      if (token) {
        const tRetry1 = Date.now();
        const retryGetFunc = getFunctionMake(globalConfig.BASE_URL, token, functionName, getMakeEnmByName(makeName));
        res = retryGetFunc.res;
        lastRequest = retryGetFunc.lastRequest;
        totalTime += Date.now() - tRetry1;
      }
    }

    // Parse response và xử lý logic
    let draftIdToDelete = null;

    if (isSuccessStatus(res.status, "GET")) {
      try {
        const funcMakeData = res.json();
        if (funcMakeData && Array.isArray(funcMakeData) && funcMakeData.length >= 1) {
          const item0 = funcMakeData[0];
          const item1 = funcMakeData.length > 1 ? funcMakeData[1] : null;

          log(`${vuInfo} ${iterInfo} | Item[0]: status=${item0.status}, id=${item0.id}, version=${item0.make_version}`);
          if (item1) {
            log(`${vuInfo} ${iterInfo} | Item[1]: status=${item1.status}, id=${item1.id}, version=${item1.make_version}`);
          }

          // === CASE 1: Item[0] là Draft ===
          if (item0.status === "Draft") {
            draftIdToDelete = item0.id;
            log(`${vuInfo} ${iterInfo} | CASE 1: Draft found at item[0] -> delete ID=${draftIdToDelete}`);
          }
          // === CASE 2: Item[0] là Official ===
          else if (item0.status === "Official") {
            log(`${vuInfo} ${iterInfo} | CASE 2: Official found at item[0] -> clone then delete`);
            
            // Tính currentVersion và nextVersion
            const currentVersion = item0.make_version;
            const nextVersion = calculateNextVersion(currentVersion);

            // Gọi cloneDraft
            const t3 = Date.now();
            const cloneResult = cloneDraft(
              globalConfig.BASE_URL,
              token,
              currentVersion,
              nextVersion,
              functionName,
              makeName,
              currentAccount.identifier
            );
            res = cloneResult.res;
            lastRequest = cloneResult.lastRequest;
            totalTime += Date.now() - t3;

            // Retry clone nếu 401
            if (res.status === 401) {
              log(`${vuInfo} ${iterInfo} | Token expired at cloneDraft -> re-login`);
              clearTokenForAccount(currentAccount);

              const tRe2 = Date.now();
              token = getTokenForAccount(currentAccount);
              totalTime += Date.now() - tRe2;

              if (token) {
                const tRetry2 = Date.now();
                const retryClone = cloneDraft(
                  globalConfig.BASE_URL,
                  token,
                  currentVersion,
                  nextVersion,
                  functionName,
                  makeName,
                  currentAccount.identifier
                );
                res = retryClone.res;
                lastRequest = retryClone.lastRequest;
                totalTime += Date.now() - tRetry2;
              }
            }

            // Parse clone response để lấy newVersion.id
            if (isSuccessStatus(res.status, "CREATE")) {
              try {
                const cloneData = res.json();
                if (cloneData && cloneData.newVersion && cloneData.newVersion.id) {
                  draftIdToDelete = cloneData.newVersion.id;
                  log(`${vuInfo} ${iterInfo} | Clone success -> got draft ID=${draftIdToDelete}`);
                } else {
                  log(`${vuInfo} ${iterInfo} | Clone success but no newVersion.id in response`);
                }
              } catch (e) {
                log(`${vuInfo} ${iterInfo} | Failed to parse clone response: ${e.message}`);
              }
            } else {
              log(`${vuInfo} ${iterInfo} | Clone failed with status: ${res.status}`);
            }
          }
        } else {
          log(`${vuInfo} ${iterInfo} | No data returned from getFunctionMake`);
        }
      } catch (e) {
        log(`${vuInfo} ${iterInfo} | Failed to parse getFunctionMake response: ${e.message}`);
      }
    }

    // 3) Gọi deleteDraft nếu có draftId
    if (draftIdToDelete) {
      const t4 = Date.now();
      const deleteResult = deleteDraft(globalConfig.BASE_URL, token, draftIdToDelete);
      res = deleteResult.res;
      lastRequest = deleteResult.lastRequest;
      totalTime += Date.now() - t4;

      // Retry delete nếu 401
      if (res.status === 401) {
        log(`${vuInfo} ${iterInfo} | Token expired at deleteDraft -> re-login`);
        clearTokenForAccount(currentAccount);

        const tRe3 = Date.now();
        token = getTokenForAccount(currentAccount);
        totalTime += Date.now() - tRe3;

        if (token) {
          const tRetry3 = Date.now();
          const retryDelete = deleteDraft(globalConfig.BASE_URL, token, draftIdToDelete);
          res = retryDelete.res;
          lastRequest = retryDelete.lastRequest;
          totalTime += Date.now() - tRetry3;
          log(`${vuInfo} ${iterInfo} | Retry delete after re-login -> ${res.status}`);
        }
      }

      if (isSuccessStatus(res.status, "DELETE")) {
        log(`${vuInfo} ${iterInfo} | Draft deleted successfully (ID: ${draftIdToDelete})`);
      } else {
        log(`${vuInfo} ${iterInfo} | Failed to delete draft (ID: ${draftIdToDelete}), status: ${res.status}`);
      }
    } else {
      res = { status: 0, body: "No draft available to delete", headers: {} };
      log(`${vuInfo} ${iterInfo} | ERROR: No draft ID to delete`);
    }
  }

  // Metrics
  opTotalTime.add(totalTime);
  const ok = isSuccessStatus(res.status, "DELETE");
  opSuccessRate.add(ok);

  // Log
  console.log(
    `${vuInfo} ${iterInfo} | Delete ${makeName}/${functionName} | Status: ${ok ? res.status : `!!! ${res.status} !!!`} | Total: ${totalTime.toFixed(2)}ms`
  );

  // Checks
  const passed = check(res, {
    "status is success (200/204)": (r) => isSuccessStatus(r.status, "DELETE"),
    "total time < 8s": () => totalTime < 8000,
  });

  if (!passed) {
    const body = res?.body ? String(res.body) : "No body";
    const maskedHeaders = { ...(lastRequest?.headers || {}) };
    if (maskedHeaders.Authorization) maskedHeaders.Authorization = "***";

    console.error(
      `CHECK FAILED | ${vuInfo} ${iterInfo} | Status: ${res.status} | Total: ${totalTime.toFixed(2)}ms | Body: ${body.slice(0, 300)} | ` +
      `Request => URL: ${lastRequest?.url ?? "-"} | Headers: ${JSON.stringify(maskedHeaders)} | Payload: ${lastRequest?.body ?? "-"}`
    );
    sleep(2);
  } else {
    sleep(Math.random() * 1 + 0.5);
  }
}

// === HELPERS ===
function getMakeEnmByName(makeName) {
  const makeMap = {
    "BMW": 4,
    "Volkswagen": 39,
    "Chrysler": 11,
  };
  return makeMap[makeName] || 4;
}

function calculateNextVersion(currentVersion) {
  if (!currentVersion || typeof currentVersion !== 'string') {
    return currentVersion;
  }
  
  const parts = currentVersion.split('.');
  if (parts.length === 3) {
    let lastPart = parseInt(parts[2]);
    lastPart += 1;
    return `${parts[0]}.${parts[1]}.${lastPart.toString().padStart(2, '0')}`;
  }
  
  return currentVersion;
}