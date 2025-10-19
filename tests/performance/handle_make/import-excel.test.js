import { formatVuInfo, getAccountForVU, log, isSuccessStatus} from "../lib/helper.js";
import { getTokenForAccount, clearTokenForAccount } from "../lib/token-management.js";
import { getExcelExportInfo, getFunctionMake, importData, getNotifications, deleteDraft } from "../lib/api-functions.js";
import { globalConfig } from "../config.js";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import exec from "k6/execution";

// === METRICS ===
const opSuccessRate = new Rate("import_success_rate");
const opTotalTime = new Trend("import_total_time");


// === MAIN ===
export default function importTestFunction() {
  const accounts = globalConfig.accountData;
  if (!accounts || accounts.length === 0) {
    sleep(1);
    return;
  }

  const currentAccount = getAccountForVU(accounts, __VU);
  const { vuInfo, iterInfo } = formatVuInfo(__VU, exec.scenario.iterationInTest);

  // Chọn test data ổn định theo VU/iteration
  const idx = (exec.scenario.iterationInTest + __VU) % globalConfig.IMPORT_EXCEL_TEST_DATA.length;
  const importTestData = globalConfig.IMPORT_EXCEL_TEST_DATA[idx];

  let res = { status: 0, body: "UNINITIALIZED", headers: {} };
  let lastRequestStep1 = null;
  let lastRequestStep2 = null;
  let lastRequestStep3 = null;
  let lastRequestStep4 = null;
  let lastRequestStep5 = null;
  let totalTime = 0;
  let stepResults = {};
  let fromVersion = null; // FromVersion từ step 1
  let needDeleteDraft = false; // Flag để check có cần delete draft không
  let draftIdToDelete = null; // ID của draft cần delete

  // 1) Lấy token (có thể từ cache)
  const t1 = Date.now();
  let token = getTokenForAccount(currentAccount);
  totalTime += Date.now() - t1;

  if (!token) {
    res = { status: 0, body: "Cannot obtain token for this account", headers: {} };
    console.log(`${vuInfo} ${iterInfo} | Account: ${currentAccount.identifier} | Login FAILED: ${res.status} | Total: ${totalTime.toFixed(2)}ms`);
  } else {
    // === STEP 1: Get Function Make (lấy make_version cũ để làm FromVersion) ===
    const t2 = Date.now();
    const step1 = getFunctionMake(
      globalConfig.BASE_URL, 
      token, 
      importTestData.feature, 
      importTestData.make_enm
    );
    res = step1.res;
    lastRequestStep1 = step1.lastRequest;
    totalTime += Date.now() - t2;
    stepResults.step1 = { status: res.status, success: isSuccessStatus(res.status, "GET") };

    // Retry step 1 if 401
    if (res.status === 401) {
      log(`${vuInfo} ${iterInfo} | Token expired at step 1 -> re-login`);
      clearTokenForAccount(currentAccount);
      
      const tRe1 = Date.now();
      token = getTokenForAccount(currentAccount);
      totalTime += Date.now() - tRe1;

      if (token) {
        const tRetry1 = Date.now();
        const retryStep1 = getFunctionMake(
          globalConfig.BASE_URL, 
          token, 
          importTestData.feature, 
          importTestData.make_enm
        );
        res = retryStep1.res;
        lastRequestStep1 = retryStep1.lastRequest;
        totalTime += Date.now() - tRetry1;
        stepResults.step1 = { status: res.status, success: isSuccessStatus(res.status, "GET") };
      }
    }

    
    if (stepResults.step1.success) {
      try {
        const step1Result = res.json();
        if (step1Result && Array.isArray(step1Result) && step1Result.length > 0) {
          const oldVersionData = step1Result[0];
          fromVersion = oldVersionData.make_version; // Lấy version cũ
          
          // ✅ CHECK STATUS - LOGIC MỚI
          if (oldVersionData.status === "Draft") {
            needDeleteDraft = true;
            draftIdToDelete = oldVersionData.id;
            log(`${vuInfo} ${iterInfo} | Step 1: Found DRAFT version (ID=${draftIdToDelete}, version=${fromVersion}) - Will delete before import`);
          } else if (oldVersionData.status === "Official") {
            log(`${vuInfo} ${iterInfo} | Step 1: Found OFFICIAL version (version=${fromVersion}) - Can import normally`);
          } else {
            log(`${vuInfo} ${iterInfo} | Step 1: Unknown status='${oldVersionData.status}' for version=${fromVersion}`);
          }
          
          log(`${vuInfo} ${iterInfo} | Step 1: Got FromVersion=${fromVersion}, Status=${oldVersionData.status}`);
        }
      } catch (e) {
        log(`${vuInfo} ${iterInfo} | Failed to parse step 1 response: ${e.message}`);
      }
    }

    if (fromVersion) {
      // ✅ STEP 1.5: DELETE DRAFT IF NEEDED - LOGIC MỚI
      if (needDeleteDraft && draftIdToDelete) {
        const tDelete = Date.now();
        const deleteStep = deleteDraft(globalConfig.BASE_URL, token, draftIdToDelete);
        res = deleteStep.res;
        totalTime += Date.now() - tDelete;
        stepResults.stepDelete = { status: res.status, success: isSuccessStatus(res.status, "DELETE") };
        
        if (stepResults.stepDelete.success) {
          log(`${vuInfo} ${iterInfo} | Step Delete: Successfully deleted draft ID=${draftIdToDelete}`);
        } else {
          log(`${vuInfo} ${iterInfo} | Step Delete: Failed to delete draft ID=${draftIdToDelete}, status=${res.status}`);
          // Có thể tiếp tục hoặc dừng tùy business logic
        }
        
        // Retry step 1 if delete failed với 401
        if (res.status === 401) {
          log(`${vuInfo} ${iterInfo} | Token expired at delete step -> re-login`);
          clearTokenForAccount(currentAccount);
          
          const tReDelete = Date.now();
          token = getTokenForAccount(currentAccount);
          totalTime += Date.now() - tReDelete;

          if (token) {
            const tRetryDelete = Date.now();
            const retryDeleteStep = deleteDraft(globalConfig.BASE_URL, token, draftIdToDelete);
            res = retryDeleteStep.res;
            totalTime += Date.now() - tRetryDelete;
            stepResults.stepDelete = { status: res.status, success: isSuccessStatus(res.status, "DELETE") };
          }
        }
      }

      // === STEP 2: Get Excel Export Info ===
      // Load zip file content
      const zipFileContent = importTestData.zipFileContent;
      const zipUrl = importTestData.zipUrl;

      const t3 = Date.now();
      const step2 = getExcelExportInfo(
        globalConfig.BASE_URL, 
        token, 
        zipUrl, // URL chỉ để reference
        importTestData.feature, 
        importTestData.make_enm
      );
      res = step2.res;
      lastRequestStep2 = step2.lastRequest;
      totalTime += Date.now() - t3;
      stepResults.step2 = { status: res.status, success: isSuccessStatus(res.status, "CREATE") };

      if (stepResults.step2.success) {
        // === STEP 3: Get Function Make (lấy version mới sau khi export) ===
        const t4 = Date.now();
        const step3 = getFunctionMake(
          globalConfig.BASE_URL, 
          token, 
          importTestData.feature, 
          importTestData.make_enm
        );
        res = step3.res;
        lastRequestStep3 = step3.lastRequest;
        totalTime += Date.now() - t4;
        stepResults.step3 = { status: res.status, success: isSuccessStatus(res.status, "GET") };

        let newVersionData = null;
        if (stepResults.step3.success) {
          try {
            const step3Result = res.json();
            if (step3Result && Array.isArray(step3Result) && step3Result.length > 0) {
              newVersionData = step3Result[0]; // Lấy version mới nhất
              log(`${vuInfo} ${iterInfo} | Step 3: Got newVersion - ID=${newVersionData.id}, makeVersion=${newVersionData.make_version}, enumVersion=${newVersionData.enum_version}`);
            }
          } catch (e) {
            log(`${vuInfo} ${iterInfo} | Failed to parse step 3 response: ${e.message}`);
          }
        }

        if (newVersionData && newVersionData.id) {
          // === STEP 4: Import Data ===
          const importPayload = {
            commonVersion: newVersionData.enum_version,
            feature: importTestData.feature,
            market: importTestData.market,
            make: importTestData.make,
            makeEnm: importTestData.make_enm,
            makeVersion: newVersionData.make_version,
            newVersionId: newVersionData.id,
            email: currentAccount.identifier, // Lấy động từ account
            FromVersion: fromVersion, // Dùng version từ step 1
          };

          const t5 = Date.now();
          const step4 = importData(
            globalConfig.BASE_URL_IMPORT, 
            token, 
            importPayload, 
            zipFileContent
          );
          res = step4.res;
          lastRequestStep4 = step4.lastRequest;
          totalTime += Date.now() - t5;
          stepResults.step4 = { status: res.status, success: isSuccessStatus(res.status, "CREATE") };

          if (stepResults.step4.success) {
            // === STEP 5: Check Notifications (optional) ===
            sleep(2); // Đợi hệ thống xử lý

            const t6 = Date.now();
            const step5 = getNotifications(
              globalConfig.BASE_URL, 
              token, 
              currentAccount.identifier,
              5, 
              true, 
              false
            );
            res = step5.res; // Final result
            lastRequestStep5 = step5.lastRequest;
            totalTime += Date.now() - t6;
            stepResults.step5 = { status: res.status, success: isSuccessStatus(res.status, "GET") };
          
            if (stepResults.step5.success) {
              try {
                const notifications = res.json();
                if (notifications && notifications.data && Array.isArray(notifications.data)) {
                  const importNotification = notifications.data.find(n => 
                    n.title && n.title.includes(importTestData.make) && 
                    n.title.includes(importTestData.feature) &&
                    n.title.includes("New Draft Version")
                  );
                  if (importNotification) {
                    log(`${vuInfo} ${iterInfo} | Import success notification found: ${importNotification.title}`);
                  }
                }
              } catch (e) {
                log(`${vuInfo} ${iterInfo} | Failed to parse notifications: ${e.message}`);
              }
            }
          } else {
            log(`${vuInfo} ${iterInfo} | Step 4 (Import Data) failed with status: ${stepResults.step4.status}`);
          }
        } else {
          res = { status: 0, body: "No new version data available for import", headers: {} };
          log(`${vuInfo} ${iterInfo} | Step 3 failed or no new version data found`);
        }
      } else {
        log(`${vuInfo} ${iterInfo} | Step 2 (Get Excel Export Info) failed with status: ${stepResults.step2.status}`);
      }
    } else {
      res = { status: 0, body: "No FromVersion available", headers: {} };
      log(`${vuInfo} ${iterInfo} | Step 1 failed or no FromVersion found`);
    }
  }

  // Metrics
  opTotalTime.add(totalTime);
  const ok = res.status === 200;
  opSuccessRate.add(ok);

  // Log với thông tin từng step
  const stepSummary = Object.keys(stepResults).map(step => 
    `${step}:${stepResults[step].success ? stepResults[step].status : `!${stepResults[step].status}!`}`
  ).join(' | ');
  
  const extra = `${importTestData.make}/${importTestData.feature}`;
  console.log(
    `${vuInfo} ${iterInfo} | ImportExcel ${extra} | Final: ${ok ? res.status : `!!! ${res.status} !!!`} | Steps: ${stepSummary} | Total: ${totalTime.toFixed(2)}ms`
  );

  // Checks (cập nhật để check stepDelete nếu có)
  const allStepsSuccess = Object.values(stepResults).every(s => s.success);
  const passed = check(res, {
    "final status is success (200)": (r) => r.status === 200,
    "total time < 30s": () => totalTime < 30000,
    "all steps success": () => allStepsSuccess,
    "draft deleted if needed": () => needDeleteDraft ? (stepResults.stepDelete && stepResults.stepDelete.success) : true,
  });

  if (!passed) {
    // ✅ Lấy body từ response
    let bodyText = "No body";
    try {
      if (res?.body) {
        bodyText = typeof res.body === 'string' ? res.body : JSON.stringify(res.body);
      }
    } catch (e) {
      bodyText = `[Error parsing body: ${e.message}]`;
    }

    const reqForLog = lastRequestStep5 || lastRequestStep4 || lastRequestStep3 || lastRequestStep2 || lastRequestStep1;
    const maskedHeaders = { ...(reqForLog?.headers || {}) };
    if (maskedHeaders.Authorization) maskedHeaders.Authorization = "***";

    console.error(
      `CHECK FAILED | ${vuInfo} ${iterInfo} | Final Status: ${res.status} | Total: ${totalTime.toFixed(2)}ms\n` +
      `Response Body: ${bodyText.slice(0, 500)}\n` + // ✅ Log response body
      `Steps: ${stepSummary}\n` +
      `Request URL: ${reqForLog?.url ?? "-"}\n` +
      `Request Headers: ${JSON.stringify(maskedHeaders)}\n` +
      `Request Body: ${reqForLog?.body ? reqForLog.body.slice(0, 500) : "No body"}` // ✅ Log request body
    );
    sleep(3);
  } else {
    sleep(Math.random() * 2 + 1);
  }
}
