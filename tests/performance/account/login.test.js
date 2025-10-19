import { formatVuInfo, getAccountForVU, log } from "../lib/helper.js";
import { getTokenForAccount, clearTokenForAccount, getLastLoginResponse } from "../lib/token-management.js";
import { getMe } from "../lib/api-functions.js";
import { globalConfig } from "../config.js";
import { check, sleep } from "k6";
import { Rate, Trend } from "k6/metrics";
import exec from "k6/execution";


// === METRICS (tối giản cho test này) ===
const opSuccessRate = new Rate("login_success_rate");
const opTotalTime = new Trend("login_total_time");


// === MAIN ===
export default function loginTestFunction() {
  const accountData = globalConfig.accountData;
  if (!accountData || accountData.length === 0) {
    sleep(1);
    return;
  }

  const currentAccount = getAccountForVU(accountData, __VU);
  const { vuInfo, iterInfo } = formatVuInfo(__VU, exec.scenario.iterationInTest);

  // Đo total time cho chức năng: (lấy token) + (GET /users/me) [+ retry 401 nếu cần]
  let res = { status: 0, body: "UNINITIALIZED", headers: {} };
  let lastRequest = null;
  let totalTime = 0;

  // 1) Lấy token (có thể lấy từ cache)
  const t1 = Date.now();
  const token = getTokenForAccount(currentAccount);
  totalTime += Date.now() - t1;

  if (!token) {
    // Không lấy được token => lấy response từ login attempt
    const loginResponse = getLastLoginResponse(currentAccount);
    
    if (loginResponse && loginResponse.res) {
      res = loginResponse.res;
      lastRequest = loginResponse.lastRequest;
    } else {
      // ✅ Fallback: Tạo lastRequest từ thông tin account
      res = { status: 0, body: "No login response available", headers: {} };
      lastRequest = {
        method: "POST",
        url: `${globalConfig.BASE_URL}/api/auth/local`,
        headers: { 
          "Content-Type": "application/json",
          "User-Agent": "Mozilla/5.0",
          "Authorization": "***" // Không có token
        },
        body: JSON.stringify({ 
          identifier: currentAccount.identifier, 
          password: "***" // Mask password
        })
      };
    }
    
    console.log(`${vuInfo} ${iterInfo} | Account: ${currentAccount.identifier} | Login FAILED: ${res.status} | Total: ${totalTime.toFixed(2)}ms`);
  } else {
    // 2) GET /users/me (destructure để lấy res và lastRequest)
    const t2 = Date.now();
    const getMeResult = getMe(globalConfig.BASE_URL, token);
    res = getMeResult.res;
    lastRequest = getMeResult.lastRequest;
    totalTime += Date.now() - t2;

    // 3) Nếu 401 -> re-login + retry getMe
    if (res.status === 401) {
      log(`${vuInfo} ${iterInfo} | Token expired for ${currentAccount.identifier} -> re-login`);
      clearTokenForAccount(currentAccount);

      const t3 = Date.now();
      const newToken = getTokenForAccount(currentAccount);
      totalTime += Date.now() - t3;

      if (newToken) {
        const t4 = Date.now();
        const retryResult = getMe(globalConfig.BASE_URL, newToken);
        res = retryResult.res;
        lastRequest = retryResult.lastRequest;
        totalTime += Date.now() - t4;
        log(`${vuInfo} ${iterInfo} | Retry getMe after re-login -> ${res.status}`);
      } else {
        // ✅ Re-login failed, lấy loginResponse
        const failedLoginResponse = getLastLoginResponse(currentAccount);
        if (failedLoginResponse && failedLoginResponse.res) {
          res = failedLoginResponse.res;
          lastRequest = failedLoginResponse.lastRequest;
        }
      }
    }
  }

  // Metrics
  opTotalTime.add(totalTime);
  const ok = res.status === 200;
  opSuccessRate.add(ok);

  // Log gọn
  console.log(`${vuInfo} ${iterInfo} | Status: ${ok ? res.status : `!!! ${res.status} !!!`} | Total: ${totalTime.toFixed(2)}ms`);

  // Checks cơ bản
  const passed = check(res, {
    "status is 200": (r) => r.status === 200,
    "total time < 5s": () => totalTime < 5000,
  });

  if (!passed) {
    const body = res?.body ? String(res.body) : "No body";
    
    // Mask Authorization header trước khi log
    const maskedHeaders = { ...(lastRequest?.headers || {}) };
    if (maskedHeaders.Authorization) maskedHeaders.Authorization = "***";
    
    // ✅ Format body nếu là error object
    let bodyStr = body;
    if (res.status === 429 || res.status === 401 || res.status >= 400) {
      try {
        const errorObj = JSON.parse(body);
        bodyStr = JSON.stringify(errorObj);
      } catch (e) {
        bodyStr = body;
      }
    }
    
    console.error(
      `CHECK FAILED | ${vuInfo} ${iterInfo} | Status: ${res.status} | Total: ${totalTime.toFixed(2)}ms | Body: ${bodyStr.slice(0, 500)} | ` +
      `Request => URL: ${lastRequest?.url ?? "-"} | Headers: ${JSON.stringify(maskedHeaders)} | Payload: ${lastRequest?.body ?? "-"}`
    );
    sleep(2);
  } else {
    sleep(Math.random() * 1 + 0.5);
  }
}