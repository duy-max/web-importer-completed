import { formatVuInfo, getAccountForVU, log, isSuccessStatus } from "../lib/helper.js";
import { getTokenForAccount, clearTokenForAccount } from "../lib/token-management.js";
import { cloneDraft, updateReleaseNote, getFunctionMake } from "../lib/api-functions.js";
import { globalConfig } from "../config.js";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import exec from "k6/execution";

// === METRICS ===
const opSuccessRate = new Rate("edit_success_rate");
const opTotalTime = new Trend("edit_total_time");

export default function editTestFunction() {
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

  // Chọn release note template
  const noteIdx = exec.scenario.iterationInTest % globalConfig.RELEASE_NOTE_TEMPLATES.length;
  const noteTemplate = globalConfig.RELEASE_NOTE_TEMPLATES[noteIdx];

  let res = { status: 0, body: "UNINITIALIZED", headers: {} };
  let lastRequest = null;
  let totalTime = 0;

  // 1) Lấy token
  const t1 = Date.now();
  let token = getTokenForAccount(currentAccount);
  totalTime += Date.now() - t1;

  if (!token) {
    res = { status: 0, body: "Cannot obtain token for this account", headers: {} };
    console.log(`${vuInfo} ${iterInfo} | Account: ${currentAccount.identifier} | Login FAILED: ${res.status} | Total: ${totalTime.toFixed(2)}ms`);
  } else {
    // 2) Gọi getFunctionMake để lấy item đầu tiên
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
    let draftIdToEdit = null;
    let makeEnmToEdit = null;
    let makeVersionToEdit = null;

    if (isSuccessStatus(res.status, "GET")) {
      try {
        const funcMakeData = res.json();
        if (funcMakeData && Array.isArray(funcMakeData) && funcMakeData.length >= 1) {
          const item0 = funcMakeData[0];
          log(`${vuInfo} ${iterInfo} | Item[0]: status=${item0.status}, id=${item0.id}, version=${item0.make_version}`);

          // === CASE 1: Item[0] là Draft ===
          if (item0.status === "Draft") {
            draftIdToEdit = item0.id;
            makeEnmToEdit = item0.make_enm;
            makeVersionToEdit = item0.make_version;
            log(`${vuInfo} ${iterInfo} | CASE 1: Draft found at item[0] -> edit ID=${draftIdToEdit}, make_enm=${makeEnmToEdit}, version=${makeVersionToEdit}`);
          }
          // === CASE 2: Item[0] là Official ===
          else if (item0.status === "Official") {
            log(`${vuInfo} ${iterInfo} | CASE 2: Official found at item[0] -> clone then edit`);
            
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

            // Parse clone response để lấy newVersion.id, make_enm, make_version
            if (isSuccessStatus(res.status, "CREATE")) {
              try {
                const cloneData = res.json();
                if (cloneData && cloneData.newVersion) {
                  draftIdToEdit = cloneData.newVersion.id;
                  makeEnmToEdit = cloneData.newVersion.make_enm;
                  makeVersionToEdit = cloneData.newVersion.make_version;
                  log(`${vuInfo} ${iterInfo} | Clone success -> draft ID=${draftIdToEdit}, make_enm=${makeEnmToEdit}, version=${makeVersionToEdit}`);
                } else {
                  log(`${vuInfo} ${iterInfo} | Clone success but no newVersion in response`);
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

    // 3) Gọi updateReleaseNote nếu có draftId
    if (draftIdToEdit && makeEnmToEdit && makeVersionToEdit) {
      const t4 = Date.now();
      const editResult = updateReleaseNote(
        globalConfig.BASE_URL,
        token,
        draftIdToEdit,
        makeEnmToEdit,
        makeVersionToEdit,
        noteTemplate.rdNote,
        noteTemplate.releaseNote,
        noteTemplate.libLog
      );
      res = editResult.res;
      lastRequest = editResult.lastRequest;
      totalTime += Date.now() - t4;

      // Retry edit nếu 401
      if (res.status === 401) {
        log(`${vuInfo} ${iterInfo} | Token expired at updateReleaseNote -> re-login`);
        clearTokenForAccount(currentAccount);

        const tRe3 = Date.now();
        token = getTokenForAccount(currentAccount);
        totalTime += Date.now() - tRe3;

        if (token) {
          const tRetry3 = Date.now();
          const retryEdit = updateReleaseNote(
            globalConfig.BASE_URL,
            token,
            draftIdToEdit,
            makeEnmToEdit,
            makeVersionToEdit,
            noteTemplate.rdNote,
            noteTemplate.releaseNote,
            noteTemplate.libLog
          );
          res = retryEdit.res;
          lastRequest = retryEdit.lastRequest;
          totalTime += Date.now() - tRe3;
          log(`${vuInfo} ${iterInfo} | Retry edit after re-login -> ${res.status}`);
        }
      }

      if (isSuccessStatus(res.status, "UPDATE")) {
        log(`${vuInfo} ${iterInfo} | Draft edited successfully (ID: ${draftIdToEdit})`);
      } else {
        log(`${vuInfo} ${iterInfo} | Failed to edit draft (ID: ${draftIdToEdit}), status: ${res.status}`);
      }
    } else {
      res = { status: 0, body: "No draft available to edit or missing make_enm/make_version", headers: {} };
      log(`${vuInfo} ${iterInfo} | ERROR: Missing draft ID or make info (id=${draftIdToEdit}, enm=${makeEnmToEdit}, ver=${makeVersionToEdit})`);
    }
  }

  // Metrics
  opTotalTime.add(totalTime);
  const ok = isSuccessStatus(res.status, "UPDATE");
  opSuccessRate.add(ok);

  // Log gọn
  const extra = `${makeName}/${functionName}`;
  console.log(
    `${vuInfo} ${iterInfo} | Edit ${extra} | Status: ${ok ? res.status : `!!! ${res.status} !!!`} | Total: ${totalTime.toFixed(2)}ms`
  );

  // Checks
  const passed = check(res, {
    "status is success (200)": (r) => isSuccessStatus(r.status, "UPDATE"),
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