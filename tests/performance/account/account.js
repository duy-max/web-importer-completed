// Import các test functions từ file riêng
import { default as loginTestFunction } from './login.test.js';


// Wrapper functions để gọi
export function loginTest() {
  return loginTestFunction();
}

export const accountFunctions = {
  login: loginTest,
};