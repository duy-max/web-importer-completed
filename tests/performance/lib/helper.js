import { globalConfig } from "../config.js";

export function nowSeconds() {
    return Math.floor(Date.now() / 1000);
}

export function log(...args) {
    console.log(...args);
}

/**
 * Categorize response time into predefined time buckets.
 *
 * Args:
 *   responseTime (number): The response time in milliseconds.
 *
 * Returns:
 *   string: The time bucket label (e.g., "<500ms", "500ms-1s").
 */
export function getTimeBucket(responseTime) {
    const thresholds = globalConfig.RESPONSE_TIME_THRESHOLDS;
    
    if (responseTime < thresholds.FAST) {
        return "<500ms";
    } else if (responseTime < thresholds.MEDIUM) {
        return "500ms-1s";
    } else if (responseTime < thresholds.SLOW) {
        return "1s-2s";
    } else if (responseTime < thresholds.VERY_SLOW) {
        return "2s-5s";
    } else {
        return ">=5s";
    }
}

/**
 * Check if a status code indicates success for a given operation type.
 *
 * Args:
 *   status (number): The HTTP status code.
 *   operationType (string): The operation type (default: 'CREATE').
 *
 * Returns:
 *   boolean: True if the status is considered successful, otherwise false.
 */
export function isSuccessStatus(status, operationType = 'CREATE') {
    const successCodes = globalConfig.SUCCESS_CODES[operationType] || globalConfig.SUCCESS_CODES.CREATE;
    return successCodes.includes(status);
}

/**
 * Format virtual user (VU) and iteration information.
 *
 * Args:
 *   vu (number): The virtual user number.
 *   iteration (number): The iteration number.
 *
 * Returns:
 *   object: An object with formatted VU and iteration info.
 */
export function formatVuInfo(vu, iteration) {
    return {
        vuInfo: `VU ${vu.toString().padStart(3)}`,
        iterInfo: `Iter ${iteration.toString().padStart(4)}`
    };
}

/**
 * Get an account for a specific virtual user (VU).
 *
 * Args:
 *   accountData (array): The list of account data.
 *   vu (number): The virtual user number.
 *
 * Returns:
 *   object: The account assigned to the VU.
 */
export function getAccountForVU(accountData, vu) {
    return accountData[(vu - 1) % accountData.length];
}

/**
 * Retrieve test data by index, cycling through the data if the index exceeds the length.
 *
 * Args:
 *   testData (array): The list of test data.
 *   index (number): The index to retrieve.
 *
 * Returns:
 *   any: The test data at the given index.
 */
export function getTestDataByIndex(testData, index) {
    return testData[index % testData.length];
}





