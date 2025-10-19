import { formatVuInfo, getAccountForVU, log, isSuccessStatus } from "../lib/helper.js";
import { getTokenForAccount, clearTokenForAccount, getLastLoginResponse } from "../lib/token-management.js";
import { cloneDraft, getFunctionMake, deleteDraft } from "../lib/api-functions.js";
import { globalConfig } from "../config.js";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import exec from "k6/execution";


// === METRICS ===
const opSuccessRate = new Rate("clone_success_rate");
const opTotalTime = new Trend("clone_total_time");


// === MAIN ===
export default function cloneTestFunction() {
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
    let needDeleteDraft = false;
    let draftIdToDelete = null;
    let currentVersion = null;
    let nextVersion = null;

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
            needDeleteDraft = true;
            draftIdToDelete = item0.id;
            
            // currentVersion lấy từ item[1]
            if (item1) {
              currentVersion = item1.make_version;
              nextVersion = calculateNextVersion(currentVersion);
              log(`${vuInfo} ${iterInfo} | CASE 1: Draft found -> delete draft ID=${draftIdToDelete}, use item[1] version=${currentVersion}`);
            } else {
              log(`${vuInfo} ${iterInfo} | ERROR: Item[0] is Draft but no item[1] available`);
            }
          }
          // === CASE 2: Item[0] là Official ===
          else if (item0.status === "Official") {
            // currentVersion lấy từ item[0]
            currentVersion = item0.make_version;
            nextVersion = calculateNextVersion(currentVersion);
            log(`${vuInfo} ${iterInfo} | CASE 2: Official found -> use item[0] version=${currentVersion}, next=${nextVersion}`);
          }
        } else {
          log(`${vuInfo} ${iterInfo} | No data returned from getFunctionMake`);
        }
      } catch (e) {
        log(`${vuInfo} ${iterInfo} | Failed to parse getFunctionMake response: ${e.message}`);
      }
    }

    // 3) Nếu cần xóa Draft (CASE 1), gọi deleteDraft
    if (needDeleteDraft && draftIdToDelete) {
      const t3 = Date.now();
      const deleteResult = deleteDraft(globalConfig.BASE_URL, token, draftIdToDelete);
      res = deleteResult.res;
      lastRequest = deleteResult.lastRequest;
      totalTime += Date.now() - t3;

      // Retry nếu 401
      if (res.status === 401) {
        log(`${vuInfo} ${iterInfo} | Token expired at deleteDraft -> re-login`);
        clearTokenForAccount(currentAccount);
        
        const tRe2 = Date.now();
        token = getTokenForAccount(currentAccount);
        totalTime += Date.now() - tRe2;

        if (token) {
          const tRetry2 = Date.now();
          const retryDelete = deleteDraft(globalConfig.BASE_URL, token, draftIdToDelete);
          res = retryDelete.res;
          lastRequest = retryDelete.lastRequest;
          totalTime += Date.now() - tRetry2;
        }
      }

      if (isSuccessStatus(res.status, "DELETE")) {
        log(`${vuInfo} ${iterInfo} | Draft deleted successfully (ID: ${draftIdToDelete})`);
      } else {
        log(`${vuInfo} ${iterInfo} | Failed to delete Draft (ID: ${draftIdToDelete}), status: ${res.status}`);
      }
    }

    // 4) Gọi cloneDraft
    if (currentVersion && nextVersion) {
      const t4 = Date.now();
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
      totalTime += Date.now() - t4;

      // Retry nếu 401
      if (res.status === 401) {
        log(`${vuInfo} ${iterInfo} | Token expired at cloneDraft -> re-login`);
        clearTokenForAccount(currentAccount);

        const tRe3 = Date.now();
        token = getTokenForAccount(currentAccount);
        totalTime += Date.now() - tRe3;

        if (token) {
          const tRetry3 = Date.now();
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
          totalTime += Date.now() - tRetry3;
          log(`${vuInfo} ${iterInfo} | Retry clone after re-login -> ${res.status}`);
        }
      }
    } else {
      res = { status: 0, body: "Cannot determine currentVersion/nextVersion", headers: {} };
      log(`${vuInfo} ${iterInfo} | ERROR: Missing version data, cannot clone`);
    }
  }

  // Metrics
  opTotalTime.add(totalTime);
  const ok = isSuccessStatus(res.status, "CREATE"); // CREATE: [200, 201]
  opSuccessRate.add(ok);

  // Log
  console.log(
    `${vuInfo} ${iterInfo} | Clone ${makeName}/${functionName} | Status: ${ok ? res.status : `!!! ${res.status} !!!`} | Total: ${totalTime.toFixed(2)}ms`
  );

  // Checks cơ bản
  const passed = check(res, {
    "status is success (200/201)": (r) => isSuccessStatus(r.status, "CREATE"),
    "total time < 10s": () => totalTime < 10000,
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

// Helper: Map makeName -> make_enm
function getMakeEnmByName(makeName) {
  const makeMap = {
    "BMW": 4,
    "Volkswagen": 39,
    "Chrysler": 11,
  };
  return makeMap[makeName] || 4;
}

// Helper: Tính nextVersion (version + 1)
function calculateNextVersion(currentVersion) {
  if (!currentVersion || typeof currentVersion !== 'string') {
    return currentVersion;
  }
  
  // Parse version format "02.00.17" -> [02, 00, 17]
  const parts = currentVersion.split('.');
  if (parts.length === 3) {
    let lastPart = parseInt(parts[2]);
    lastPart += 1;
    return `${parts[0]}.${parts[1]}.${lastPart.toString().padStart(2, '0')}`;
  }
  
  return currentVersion; // Fallback
}