import http from "k6/http";
import { log} from "./helper.js";
import { clearTokenForAccount } from "./token-management.js";


/**
 * Perform a login request to retrieve a token.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   identifier (string): The user identifier (e.g., email).
 *   password (string): The user password.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function login(BASE_URL, identifier, password) {
    const url = `${BASE_URL}/api/auth/local`;
    const headers = { 
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0"
    };
    const payload = JSON.stringify({ identifier, password });
    
    const lastRequest = {
        method: "POST",
        url,
        headers,       
        body: payload,
    };

    try {
        const res = http.post(url, payload, { 
            headers, 
            insecureSkipTLSVerify: true,
            timeout: '30s' // Thêm timeout
        });

        // Kiểm tra response hợp lệ
        if (!res || res.status === undefined) {
            log(`⚠️ Login response invalid for ${identifier}: ${JSON.stringify(res)}`);
            return {
                res: { 
                    status: 0, 
                    body: "Invalid response from server",
                    error: res?.error || "Unknown error",
                    headers: {} 
                }, 
                lastRequest
            };
        }

        return { res, lastRequest };
    } catch (error) {
        log(`❌ Login exception for ${identifier}: ${error.message || error}`);
        return {
            res: { 
                status: 0, 
                body: `Login exception: ${error.message || error}`,
                headers: {} 
            }, 
            lastRequest
        };
    }
}

/**
 * Retrieve user details using the "me" endpoint.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   token (string): The authorization token.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function getMe(BASE_URL, token) {
    const url = `${BASE_URL}/api/users/me`;
    const headers = {
        "Content-Type": "application/json",
        "Authorization": `Bearer ${token}`,
    };
    const lastRequest = {
        method: "GET",
        url,
        headers,       
        body: null,
    };
    const res = http.get(url, { headers });

    return {res, lastRequest};
}

/**
 * Clone a draft version.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   token (string): The authorization token.
 *   currentVersion (string): The current version to clone.
 *   nextVersion (string): The new version to create.
 *   feature (string): The feature name.
 *   make (string): The make name.
 *   email (string): The user email.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function cloneDraft(BASE_URL, token, currentVersion, nextVersion, feature, make, email) {
    const url = `${BASE_URL}/api/version/clone-data`;
    const headers = {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
    };

    const payload = JSON.stringify({
        currentVersion: currentVersion,
        nextVersion: nextVersion,
        feature: feature,
        make: make,
        type: 1,
        email: email,
        fromType: 1
    });

    const lastRequest = {
        method: "POST",
        url,
        headers,       
        body: payload,
    };

    const res = http.post(url, payload, { 
        headers,
        timeout: '60s'
    });

    return {res, lastRequest};
}

/**
 * Delete a draft version.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   token (string): The authorization token.
 *   draftId (string): The ID of the draft to delete.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function deleteDraft(BASE_URL, token, draftId) {
    const url = `${BASE_URL}/api/versions/${draftId}`;
    const headers = { Authorization: `Bearer ${token}` };

    const lastRequest = {
        method: "DELETE",
        url,
        headers,       
        body: null,
    };

    const res = http.del(url, null, { headers });

    return { res, lastRequest };
}

/**
 * Update the release note for a draft version.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   token (string): The authorization token.
 *   draftId (string): The ID of the draft.
 *   makeEnm (string): The make enum.
 *   makeVersion (string): The make version.
 *   rdNote (string): The RD note.
 *   releaseNote (string): The release note.
 *   libLog (string): The library log.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function updateReleaseNote(BASE_URL, token, draftId, makeEnm, makeVersion, rdNote, releaseNote, libLog) {
    const url = `${BASE_URL}/api/version/update_release_note`;
    const headers = {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
    };

    const payload = JSON.stringify({
        id: draftId,
        make_enm: makeEnm,
        make_version: makeVersion,
        release_note: releaseNote,
        rad_note: rdNote,
        lib_log: libLog,
        status: "Draft"
    });

    const lastRequest = {
        method: "PUT",
        url,
        headers,       
        body: payload,
    };

    const res = http.put(url, payload, { headers });

    return {res, lastRequest};
}

/**
 * Download an Excel file.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   token (string): The authorization token.
 *   makeEnm (string): The make enum.
 *   makeName (string): The make name.
 *   makeVersion (string): The make version.
 *   feature (string): The feature name.
 *   email (string): The user email.
 *   enumVersion (string): The enum version.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function downloadExcel(BASE_URL, token, makeEnm, makeName, makeVersion, feature, email, enumVersion) {
    const url = `${BASE_URL}/api/function/export-excel-data`;
    const headers = {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
    };

    const payload = JSON.stringify({
        make_enm: makeEnm,
        make_name: makeName,
        makeVersion: makeVersion,
        feature: feature,
        email: email,
        enum_version: enumVersion
    });

    const lastRequest = {
        method: "POST",
        url,
        headers,       
        body: payload,
    };

    const res = http.post(url, payload, { 
        headers,
        timeout: '60s' 
    });

    return {res, lastRequest};
}

/**
 * Handle API errors and log appropriate messages.
 *
 * Args:
 *   response (object): The API response object.
 *   vuInfo (object): Virtual user information.
 *   iterInfo (object): Iteration information.
 *   account (object): The account object.
 *   operationType (string): The operation type (default: 'API').
 *
 * Returns:
 *   string: The error type.
 */
export function handleApiError(response, vuInfo, iterInfo, account, operationType = 'API') {
    const { vuInfo: vu, iterInfo: iter } = vuInfo;
    
    if (response.status === 401) {
        log(`${vu} ${iter} | Token expired for ${account.identifier} - clearing cache`);
        clearTokenForAccount(account);
        return 'TOKEN_EXPIRED';
    } else if (response.status === 403) {
        log(`${vu} ${iter} | Permission denied for ${account.identifier}`);
        return 'PERMISSION_DENIED';
    } else if (response.status === 404) {
        log(`${vu} ${iter} | Resource not found`);
        return 'NOT_FOUND';
    } else if (response.status === 409) {
        log(`${vu} ${iter} | ${operationType} conflict`);
        return 'CONFLICT';
    } else if (response.status === 422) {
        log(`${vu} ${iter} | ${operationType} validation error`);
        return 'VALIDATION_ERROR';
    } else if (response.status === 429) {
        log(`${vu} ${iter} | Rate limited`);
        return 'RATE_LIMITED';
    } else if (response.status >= 500) {
        log(`${vu} ${iter} | Server error: ${response.status}`);
        return 'SERVER_ERROR';
    }
    
    return 'UNKNOWN_ERROR';
}

/**
 * Retrieve Excel export information.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   token (string): The authorization token.
 *   zipUrl (string): The URL of the zip file.
 *   feature (string): The feature name.
 *   makeEnm (string): The make enum.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function getExcelExportInfo(BASE_URL, token, zipUrl, feature, makeEnm) {
    const apiUrl = `${BASE_URL}/api/function/get-excel-export-info`;
    const headers = {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
    };

    const payload = JSON.stringify({
        url: zipUrl,
        feature: feature,
        make_enm: makeEnm,
    });

    const lastRequest = {
        method: "POST",
        url: apiUrl,
        headers,       
        body: payload,
    };

    const res = http.post(apiUrl, payload, { headers });

    return { res, lastRequest };
}

/**
 * Retrieve function make information.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   token (string): The authorization token.
 *   feature (string): The feature name.
 *   makeEnm (string): The make enum.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function getFunctionMake(BASE_URL, token, feature, makeEnm) {
    const url = `${BASE_URL}/api/version/function_make?feature=${feature}&make_enm=${makeEnm}`;
    const headers = {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
    };

    const lastRequest = {
        method: "GET",
        url,
        headers,       
        body: null,
    };

    const res = http.get(url, 
        { 
            headers, 
            timeout: "90s"
        }
    
    );

    return { res, lastRequest };
}

/**
 * Import data using a zip file.
 *
 * Args:
 *   BASE_URL_IMPORT (string): The base URL of the import API.
 *   token (string): The authorization token.
 *   importPayload (object): The payload for the import request.
 *   zipFileContent (Buffer): The content of the zip file.
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function importData(BASE_URL_IMPORT, token, importPayload, zipFileContent) {
    const url = `${BASE_URL_IMPORT}/api/importdata`;
    
    // Create multipart form data
    const formData = {
        commonVersion: importPayload.commonVersion,
        feature: importPayload.feature,
        market: importPayload.market,
        make: importPayload.make,
        makeEnm: importPayload.makeEnm.toString(),
        makeVersion: importPayload.makeVersion,
        newVersionId: importPayload.newVersionId.toString(),
        email: importPayload.email,
        FromVersion: importPayload.FromVersion,
        zipFile: http.file(zipFileContent, "Chrysler_Vindecode.zip" , 'application/zip'),
    };

    const payloadForLog = {
        commonVersion: importPayload.commonVersion,
        feature: importPayload.feature,
        market: importPayload.market,
        make: importPayload.make,
        makeEnm: importPayload.makeEnm.toString(),
        makeVersion: importPayload.makeVersion,
        newVersionId: importPayload.newVersionId.toString(),
        email: importPayload.email,
        FromVersion: importPayload.FromVersion,
        zipFile: `[Binary file: ${zipFileContent.byteLength} bytes]`
    };

    const lastRequest = {
        method: "POST",
        url,
        headers: { Authorization: `Bearer ${token}` },       
        body: JSON.stringify(payloadForLog, null, 2), // ✅ Log readable payload
    };

    const res = http.post(url, formData, {
        headers: { Authorization: `Bearer ${token}` },
        timeout: '180s' // ✅ Tăng timeout cho import

    });

    return { res, lastRequest };
}

/**
 * Retrieve notifications for a user.
 *
 * Args:
 *   BASE_URL (string): The base URL of the API.
 *   token (string): The authorization token.
 *   email (string): The user email.
 *   pageSize (number): The number of notifications per page (default: 5).
 *   isNew (boolean): Whether to fetch only new notifications (default: true).
 *   isError (boolean): Whether to fetch only error notifications (default: false).
 *
 * Returns:
 *   object: Contains the response and the last request details.
 */
export function getNotifications(BASE_URL, token, email, pageSize = 5, isNew = true, isError = false) {
    const url = `${BASE_URL}/api/notification/get-all?email=${email}&pageSize=${pageSize}&isNew=${isNew}&isError=${isError}`;
    const headers = {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
    };

    const lastRequest = {
        method: "GET",
        url,
        headers,       
        body: null,
    };

    const res = http.get(url, 
        { 
             headers: { Authorization: `Bearer ${token}` },
             timeout: '180s',
        }
    );

    return { res, lastRequest };
}
