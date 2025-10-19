import { globalConfig } from "../config.js";
import { login } from "./api-functions.js";
import { log, nowSeconds } from "./helper.js";

const tokenCache = new Map();
const loginResponseCache = new Map();

/**
 * Retrieve a token for the given account. If the token is cached and valid, it is returned.
 * Otherwise, a login request is performed to fetch a new token.
 *
 * Args:
 *   account (object): The account object containing `identifier` and `password`.
 *
 * Returns:
 *   string|null: The JWT token if successful, or null if login fails.
 */
export function getTokenForAccount(account) {
  const identifier = account.identifier;
  
  // Check cache
  if (tokenCache.has(identifier)) {
    const cached = tokenCache.get(identifier);
    const age = Date.now() - cached.timestamp;
    const ttl = (globalConfig.DEFAULT_TTL_SECONDS || 240) * 1000;
    
    if (age < ttl) {
      return cached.token;
    } else {
      tokenCache.delete(identifier);
    }
  }

  // Perform login
  const loginResult = login(globalConfig.BASE_URL, identifier, account.password);
  const res = loginResult.res;
  const lastRequest = loginResult.lastRequest;
  
  // lưu response, kể cả khi thất bại
  loginResponseCache.set(identifier, { res, lastRequest });

  // Log with more context
  log(`Login status for ${identifier}: ${res.status} (${res.timings?.duration || 0}ms)`);

  if (res.status === 200) {
    try {
      const body = res.json();
      if (body?.jwt) {
        tokenCache.set(identifier, {
          token: body.jwt,
          timestamp: Date.now(),
        });
        return body.jwt;
      } else {
        log(`Login success but no JWT for ${identifier}`);
      }
    } catch (e) {
      log(`Failed to parse login response for ${identifier}: ${e.message}`);
    }
  } else {
    const body = res.body ? String(res.body) : "No body";
    log(`Login failed for ${identifier}: ${res.status} - ${body.slice(0, 200)}`);
    
    // Mask password trong log
    const maskedPayload = lastRequest?.body 
      ? lastRequest.body.replace(/"password":"[^"]*"/, '"password":"***"')
      : "-";
    log(`Request => URL: ${lastRequest?.url ?? "-"} | Payload: ${maskedPayload}`);
  }

  return null;
}

/**
 * Retrieve the last login response for the given account.
 *
 * Args:
 *   account (object): The account object containing `identifier`.
 *
 * Returns:
 *   object|null: The last login response object, or null if no response is cached.
 */
export function getLastLoginResponse(account) {
  const identifier = account.identifier;
  return loginResponseCache.get(identifier) || null;
}

/**
 * Clear the cached token for the given account.
 *
 * Args:
 *   account (object): The account object containing `identifier`.
 *
 * Returns:
 *   void
 */
export function clearTokenForAccount(account) {
  const identifier = account.identifier;
  tokenCache.delete(identifier);
  log(`Token cleared for ${identifier}`);
}

/**
 * Get the current status of the token cache, including the number of cached tokens
 * and details about their age and remaining time-to-live (TTL).
 *
 * Returns:
 *   object: An object containing the count of cached tokens and their details.
 */
export function getTokenCacheStatus() {
  const cachedTokens = tokenCache.size;
  const details = {};
  
  tokenCache.forEach((info, account) => {
    const age = Date.now() - info.timestamp;
    const ttl = (globalConfig.DEFAULT_TTL_SECONDS || 240) * 1000;
    const remaining = ttl - age;
    details[account] = { age: Math.round(age/1000), remaining: Math.round(remaining/1000) };
  });
  
  return { count: cachedTokens, details };
}