import { formatVuInfo, getAccountForVU, log, isSuccessStatus } from "../lib/helper.js";
import { getTokenForAccount, clearTokenForAccount } from "../lib/token-management.js";
import { downloadExcel, getFunctionMake, deleteDraft } from "../lib/api-functions.js";
import { globalConfig } from "../config.js";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import exec from "k6/execution";

// === METRICS ===
const opSuccessRate = new Rate("download_success_rate");
const opTotalTime = new Trend("download_total_time");

export default function downloadTestFunction() {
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
    res = { status: 0, body: "Cannot obtain token for this account", headers: {} };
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
    let downloadData = null; // Chứa thông tin để download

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
            log(`${vuInfo} ${iterInfo} | CASE 1: Draft found -> delete ID=${item0.id}, then re-fetch`);
            
            // 3a) Delete draft
            const t3 = Date.now();
            const deleteResult = deleteDraft(globalConfig.BASE_URL, token, item0.id);
            res = deleteResult.res;
            lastRequest = deleteResult.lastRequest;
            totalTime += Date.now() - t3;

            // Retry delete nếu 401
            if (res.status === 401) {
              log(`${vuInfo} ${iterInfo} | Token expired at deleteDraft -> re-login`);
              clearTokenForAccount(currentAccount);

              const tRe2 = Date.now();
              token = getTokenForAccount(currentAccount);
              totalTime += Date.now() - tRe2;

              if (token) {
                const tRetry2 = Date.now();
                const retryDelete = deleteDraft(globalConfig.BASE_URL, token, item0.id);
                res = retryDelete.res;
                lastRequest = retryDelete.lastRequest;
                totalTime += Date.now() - tRetry2;
              }
            }

            if (!isSuccessStatus(res.status, "DELETE")) {
              log(`${vuInfo} ${iterInfo} | Failed to delete draft: ${res.status}`);
            } else {
              log(`${vuInfo} ${iterInfo} | Draft deleted successfully`);
              
              // 3b) Re-fetch getFunctionMake để lấy item mới
              const t4 = Date.now();
              const reFetchResult = getFunctionMake(globalConfig.BASE_URL, token, functionName, getMakeEnmByName(makeName));
              res = reFetchResult.res;
              lastRequest = reFetchResult.lastRequest;
              totalTime += Date.now() - t4;

              // Retry re-fetch nếu 401
              if (res.status === 401) {
                log(`${vuInfo} ${iterInfo} | Token expired at re-fetch -> re-login`);
                clearTokenForAccount(currentAccount);

                const tRe3 = Date.now();
                token = getTokenForAccount(currentAccount);
                totalTime += Date.now() - tRe3;

                if (token) {
                  const tRetry3 = Date.now();
                  const retryReFetch = getFunctionMake(globalConfig.BASE_URL, token, functionName, getMakeEnmByName(makeName));
                  res = retryReFetch.res;
                  lastRequest = retryReFetch.lastRequest;
                  totalTime += Date.now() - tRetry3;
                }
              }

              // Parse lại response để lấy item[0] mới
              if (isSuccessStatus(res.status, "GET")) {
                try {
                  const reFetchData = res.json();
                  if (reFetchData && Array.isArray(reFetchData) && reFetchData.length >= 1) {
                    const newItem0 = reFetchData[0];
                    log(`${vuInfo} ${iterInfo} | Re-fetched item[0]: status=${newItem0.status}, version=${newItem0.make_version}`);
                    downloadData = newItem0;
                  }
                } catch (e) {
                  log(`${vuInfo} ${iterInfo} | Failed to parse re-fetch response: ${e.message}`);
                }
              }
            }
          }
          // === CASE 2: Item[0] là Official ===
          else if (item0.status === "Official") {
            log(`${vuInfo} ${iterInfo} | CASE 2: Official found -> download directly`);
            downloadData = item0;
          }
        } else {
          log(`${vuInfo} ${iterInfo} | No data returned from getFunctionMake`);
        }
      } catch (e) {
        log(`${vuInfo} ${iterInfo} | Failed to parse getFunctionMake response: ${e.message}`);
      }
    }

    // 4) Gọi downloadExcel với downloadData
    if (downloadData) {
      const t5 = Date.now();
      const dlResult = downloadExcel(
        globalConfig.BASE_URL,
        token,
        downloadData.make_enm,
        makeName,
        downloadData.make_version,
        downloadData.feature,
        currentAccount.identifier,
        downloadData.enum_version
      );
      res = dlResult.res;
      lastRequest = dlResult.lastRequest;
      totalTime += Date.now() - t5;

      // Retry download nếu 401
      if (res.status === 401) {
        log(`${vuInfo} ${iterInfo} | Token expired at downloadExcel -> re-login`);
        clearTokenForAccount(currentAccount);

        const tRe4 = Date.now();
        token = getTokenForAccount(currentAccount);
        totalTime += Date.now() - tRe4;

        if (token) {
          const tRetry4 = Date.now();
          const retryDownload = downloadExcel(
            globalConfig.BASE_URL,
            token,
            downloadData.make_enm,
            makeName,
            downloadData.make_version,
            downloadData.feature,
            currentAccount.identifier,
            downloadData.enum_version
          );
          res = retryDownload.res;
          lastRequest = retryDownload.lastRequest;
          totalTime += Date.now() - tRetry4;
          log(`${vuInfo} ${iterInfo} | Retry download after re-login -> ${res.status}`);
        }
      }
    } else {
      res = { status: 0, body: "No data available to download", headers: {} };
      log(`${vuInfo} ${iterInfo} | ERROR: No download data available`);
    }
  }

  // Metrics
  opTotalTime.add(totalTime);
  const ok = isSuccessStatus(res.status, "GET"); // Download API trả về 200
  opSuccessRate.add(ok);

  // Log gọn
  const extra = `${makeName}/${functionName}`;
  console.log(
    `${vuInfo} ${iterInfo} | Download ${extra} | Status: ${ok ? res.status : `!!! ${res.status} !!!`} | Total: ${totalTime.toFixed(2)}ms`
  );

  // Checks
  const passed = check(res, {
    "status is success (200)": (r) => isSuccessStatus(r.status, "GET"),
    "total time < 10s": () => totalTime < 10000,
    "has response body": (r) => r.body && r.body.length > 0,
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