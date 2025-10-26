import { globalConfig } from "./config.js";
import { handleMakeFunctions } from "./handle_make/handle_make.js";
import { accountFunctions } from "./account/account.js";
import { demoFunctions } from "./demo/demo.js";


// Parse command line arguments  
const MODULE = __ENV.MODULE || null;
const FUNC = __ENV.FUNC || null;

console.log(`🚀 Starting Performance Test Suite`);
console.log(`📦 Module: ${MODULE || 'ALL'}`);
console.log(`🧪 Function: ${FUNC || 'ALL'}`);

// === MODULE MAPPING ===
const allModules = {
  account: accountFunctions,
  handle_make: handleMakeFunctions,
  demo: demoFunctions,

};

// === DETERMINE FUNCTIONS TO RUN ===
let functionsToRun = [];

if (MODULE && FUNC) {
  // Mode a: Run specific function in specific module
  if (allModules[MODULE] && allModules[MODULE][FUNC.toLowerCase()]) {
    functionsToRun.push({
      module: MODULE,
      func: FUNC.toLowerCase(),
      fn: allModules[MODULE][FUNC.toLowerCase()]
    });
  } else {
    throw new Error(`Function ${FUNC} not found in module ${MODULE}`);
  }
} else if (MODULE) {
  // Mode b: Run all functions in specific module
  if (allModules[MODULE]) {
    Object.keys(allModules[MODULE]).forEach(funcName => {
      functionsToRun.push({
        module: MODULE,
        func: funcName,
        fn: allModules[MODULE][funcName]
      });
    });
  } else {
    throw new Error(`Module ${MODULE} not found`);
  }
} else {
  // Mode c: Run all functions in all modules
  Object.keys(allModules).forEach(moduleName => {
    Object.keys(allModules[moduleName]).forEach(funcName => {
      functionsToRun.push({
        module: moduleName,
        func: funcName,
        fn: allModules[moduleName][funcName]
      });
    });
  });
}

console.log(`✅ Will run ${functionsToRun.length} function(s):`);
functionsToRun.forEach(f => console.log(`   - ${f.module}.${f.func}`));

// === CREATE FUNCTION LOOKUP MAP (GLOBAL) ===
const functionMap = {};
functionsToRun.forEach(f => {
  const key = `${f.module}_${f.func}`;
  functionMap[key] = f.fn;
});

// === DYNAMIC OPTIONS ===
export const options = {
  scenarios: {},
  thresholds: {
    http_req_failed: ['rate<0.1'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(95)', 'p(99)', 'count'],
};

let totalDuration = 0;

functionsToRun.forEach((f, index) => {
  const scenarioName = `${f.module}_${f.func}_scn`;
  
  // ✅ Tính startTime dựa trên duration tích lũy
  const startTime = `${totalDuration}s`;
  
  // ✅ Duration của mỗi scenario (tính sơ: VUs * iterations * avg_time)
  // Giả sử mỗi iteration trung bình 5s
  const estimatedDuration = Math.ceil((Number(__ENV.ITERATIONS || 10) / Number(__ENV.VUS || 10)) * 5);
  
  options.scenarios[scenarioName] = {
    executor: 'shared-iterations',
    vus: Number(__ENV.VUS || 10),
    iterations: Number(__ENV.ITERATIONS || 10),
    startTime: startTime,
    maxDuration: `${estimatedDuration + 10}s`, // ✅ Thêm buffer 10s
    exec: 'mainExecutor',
    env: {
      CURRENT_MODULE: f.module,
      CURRENT_FUNC: f.func,
    },
  };

  options.thresholds[`${f.func}_success_rate`] = ['rate>0.95'];
  options.thresholds[`${f.func}_total_time`] = ['p(95)<3500'];
  
  // ✅ Tăng totalDuration để scenario tiếp theo chạy sau
  totalDuration += estimatedDuration + 2; // +2s buffer giữa các scenarios
});

console.log(`⏱️  Estimated total test duration: ${totalDuration}s`);


// === SETUP ===
export function setup() {
  console.log("=== PERFORMANCE TEST SETUP ===");
  console.log(`Base URL: ${globalConfig.BASE_URL}`);
  console.log(`Accounts: ${globalConfig.accountData.length}`);
  
  // Chỉ trả về data có thể serialize, KHÔNG trả về functions
  return { 
    startTime: Date.now(),
    totalFunctions: functionsToRun.length
  };
}

// === MAIN EXECUTOR - Điều hướng đến function đúng ===
export function mainExecutor(data) {
  const currentModule = __ENV.CURRENT_MODULE;
  const currentFunc = __ENV.CURRENT_FUNC;
  
  // Lookup function từ global map
  const key = `${currentModule}_${currentFunc}`;
  const targetFn = functionMap[key];
  
  if (targetFn) {
    targetFn(data); // Truyền setup data nếu function cần
  } else {
    console.error(`❌ Function not found: ${currentModule}.${currentFunc}`);
  }
}

// === DEFAULT FUNCTION ===
export default function () {
  // Fallback - không dùng khi có scenarios
  console.log('⚠️ Default function called - this should not happen with scenarios');
}

// === TEARDOWN ===
export function teardown(data) {
  if (data?.startTime) {
    const secs = (Date.now() - data.startTime) / 1000;
    console.log(`⏱️  Test Duration: ${secs.toFixed(2)}s`);
  }
  console.log("=== END PERFORMANCE TEST ===");
}

export function handleSummary(data) {
  const getVal = (metric, key) =>
    (metric?.values && metric.values[key] !== undefined) ? metric.values[key] : metric?.[key];

  // const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
  const now = new Date();
  const timestamp = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}_${String(now.getHours()).padStart(2, '0')}-${String(now.getMinutes()).padStart(2, '0')}-${String(now.getSeconds()).padStart(2, '0')}`;

  const reportName = `performance-report-${timestamp}`;
  
  console.log(`📊 Generating reports for ${reportName}...`);
  
  // === TÍNH TOÁN TỔNG THỂ ===
  const totalRequests = getVal(data.metrics?.http_reqs, 'count') || 0;
  const testDurationMs = data.state?.testRunDurationMs || 0;
  const testDuration = testDurationMs / 1000; // convert to seconds
  const rps = testDuration > 0 ? totalRequests / testDuration : 0;
  
  const httpFailRate = getVal(data.metrics?.http_req_failed, 'rate') || 0;
  const failedRequests = Math.round(totalRequests * httpFailRate);
  
  let consoleSummary = `
${"=".repeat(70)}
           PERFORMANCE TEST SUMMARY - ${reportName}
${"=".repeat(70)}
🚀 Total Requests: ${totalRequests.toLocaleString()}
⏱️  Test Duration: ${testDuration.toFixed(2)}s
📊 Throughput (RPS): ${rps.toFixed(2)} req/sec
❌ Failed Requests: ${failedRequests} (${(httpFailRate * 100).toFixed(2)}%)
✅ Success Rate: ${((1 - httpFailRate) * 100).toFixed(2)}%
${"-".repeat(70)}
`;
  
  // Generate summary for each function that was run
  functionsToRun.forEach(f => {
    const funcKey = f.func;
    const sr = getVal(data.metrics?.[`${funcKey}_success_rate`], 'rate');
    const avg = getVal(data.metrics?.[`${funcKey}_total_time`], 'avg');
    const p95 = getVal(data.metrics?.[`${funcKey}_total_time`], 'p(95)');
    const max = getVal(data.metrics?.[`${funcKey}_total_time`], 'max');
    const count = getVal(data.metrics?.[`${funcKey}_total_time`], 'count');
    
    consoleSummary += `\n📦 ${f.module}.${f.func}:\n`;
    if (count !== undefined) consoleSummary += `   🔢 Total Calls: ${count}\n`;
    if (sr !== undefined) consoleSummary += `   ✅ Success Rate: ${(sr * 100).toFixed(2)}%\n`;
    if (avg !== undefined) consoleSummary += `   ⚡ Avg Time: ${avg.toFixed(2)}ms\n`;
    if (p95 !== undefined) consoleSummary += `   📈 P95 Time: ${p95.toFixed(2)}ms\n`;
    if (max !== undefined) consoleSummary += `   🔝 Max Time: ${max.toFixed(2)}ms\n`;
  });
  
  consoleSummary += "=".repeat(70);
  
  return { 
    'stdout': consoleSummary ,
     [`../../reports/${reportName}.txt`]: consoleSummary,
  };
}