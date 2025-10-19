import { SharedArray } from 'k6/data';


const ZIP_DISPLAY_PATH = './test_data/Chrysler_Vindecode.zip'; // for logs only
let zipFileContent = null;

console.log(`Attempting to load: ${ZIP_DISPLAY_PATH}`);
try {
  // Do not use a variable here; must be a string literal
  zipFileContent = open('./test_data/Chrysler_Vindecode.zip', 'b');
  const size = (zipFileContent && (zipFileContent.byteLength ?? zipFileContent.length)) || 0;
  console.log(`Zip file loaded successfully (size: ${size} bytes)`);
} catch (err) {
  console.error(`Exception while loading zip file: ${String(err)}`);
}



export const globalConfig = {
  BASE_URL: "https://importers.cartek.com.vn",
  BASE_URL_IMPORT: "https://importerservice.cartek.com.vn",
  accountData: new SharedArray('accountData', function () {
    return [...Array(30).keys()].map(i => ({
      identifier: `qc${i + 1}@vn.innova.com`,
      password: "123456789"
    }));
  }),

  // === BASE OPTIONS (without module-specific thresholds) ===
  // baseOptions: {
  //   scenarios: {
  //     batch_1: {
  //       executor: 'shared-iterations',
  //       vus: 10,
  //       iterations: 10,
  //       startTime: '0s',
  //     },
  //   },
  //   thresholds: {
  //     http_req_failed: ['rate<0.1'],     // Common threshold
  //   },
  //   summaryTrendStats: ['avg', 'min', 'med', 'max', 'p(95)', 'p(99)', 'count'],
  // },

  // === DEFAULTS FOR PER-TEST THRESHOLDS ===
  DEFAULT_SUCCESS_RATE_MIN: 0.95, // rate > 0.95
  DEFAULT_SLA_MS: 3000,           // p(95) < 3000ms
  DEFAULT_SLA_MS_PER_MODULE: {
    account: 3000,
    handle_make: 3500,
  },

  // === DYNAMIC OPTIONS BUILDER (per test) ===
  // getOptionsForModule: function (moduleName, testName) {
  //   const options = JSON.parse(JSON.stringify(this.baseOptions)); // Deep copy

  //   const opKey = String(testName || '')
  //     .toLowerCase()
  //     .replace(/[^a-z0-9]+/g, '_')
  //     .replace(/^_|_$/g, '');

  //   // Cho phép override qua ENV khi cần
  //   const httpFailMax = Number(__ENV.HTTP_FAIL_RATE_MAX || 0.1);
  //   const successMin = Number(__ENV.SUCCESS_RATE_MIN || this.DEFAULT_SUCCESS_RATE_MIN);
  //   const slaMs = Number(
  //     __ENV.SLA_MS ||
  //     this.DEFAULT_SLA_MS_PER_MODULE?.[moduleName] ||
  //     this.DEFAULT_SLA_MS
  //   );

  //   // Gộp thresholds: luôn có http_req_failed + per-test metrics
  //   options.thresholds = {
  //     http_req_failed: [`rate<${httpFailMax}`],
  //     [`${opKey}_success_rate`]: [`rate>${successMin}`],
  //     [`${opKey}_total_time`]: [`p(95)<${slaMs}`],
  //   };

  //   return options;
  // },

  // === COMMON TEST CONFIGURATIONS ===
  DEFAULT_TTL_SECONDS: 240,
  PASSWORD: "123456789",

  // === TEST DATA CONFIGURATIONS ===
  BMW_TEST_DATA: [
    { makeName: "BMW", functionName: "Common" },
    // { makeName: "BMW", functionName: "Ymme" },
    // { makeName: "BMW", functionName: "VinDecode" },

  ],

  // === RESPONSE TIME THRESHOLDS ===
  RESPONSE_TIME_THRESHOLDS: {
    FAST: 500,      // <500ms
    MEDIUM: 1000,   // 500ms-1s
    SLOW: 2000,     // 1s-2s
    VERY_SLOW: 5000 // 2s-5s
  },

  // === SUCCESS STATUS CODES ===
  SUCCESS_CODES: {
    CREATE: [200, 201],
    DELETE: [200, 204],
    UPDATE: [200],
    GET: [200]
  },

  // === RELEASE NOTE TEMPLATES ===
  RELEASE_NOTE_TEMPLATES: [
    {
      rdNote: "Performance improvements and bug fixes",
      releaseNote: "This release includes performance optimizations and critical bug fixes for improved stability.",
      libLog: "Updated core libraries and dependencies"
    },
    {
      rdNote: "New features and enhancements",
      releaseNote: "Added new functionality and enhanced existing features based on user feedback.",
      libLog: "Added new modules and updated existing components"
    },
    {
      rdNote: "Security updates and patches",
      releaseNote: "Important security updates and vulnerability patches included in this release.",
      libLog: "Security patches applied to core modules"
    },
    {
      rdNote: "Maintenance release",
      releaseNote: "Regular maintenance release with minor improvements and fixes.",
      libLog: "Routine maintenance and code cleanup"
    },
    {
      rdNote: "Feature enhancement release",
      releaseNote: "Enhanced existing features with improved user experience and performance.",
      libLog: "Feature enhancements and UI improvements"
    }
  ],

  // === IMPORT EXCEL TEST DATA ===
  IMPORT_EXCEL_TEST_DATA: [
    {
      feature: "VinDecode",
      make_enm: 8,
      make: "Chrysler",
      market: "US",
      // email: "qcteam.rdhw@vn.innova.com",
      zipUrl: "https://sql-managerment.s3.ap-southeast-1.amazonaws.com/development/ExcelExport/Chrysler_Vindecode.zip",
      zipFileName: "Chrysler_Vindecode.zip",
      zipFileContent: zipFileContent, // Lưu content đã load sẵn
    },
  ],
};
