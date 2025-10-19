// Import các test functions từ file riêng
// import { default as editTestFunction } from './edit.test.js';
import { default as editTestFunction } from './edit.test.js';
import { default as deleteTestFunction } from './delete.test.js';
import { default as downloadTestFunction } from './download.test.js';
import { default as cloneTestFunction } from './clone.test.js';
import { default as importTestFunction } from './import-excel.test.js';

// Wrapper functions để gọi
export function editTest() {
  return editTestFunction();
}

export function deleteTest() {
  return deleteTestFunction();
}

export function downloadTest() {
  return downloadTestFunction();
}

export function cloneTest() {
  return cloneTestFunction();
}

export function importExcelTest() {
  return importTestFunction();
}

export const handleMakeFunctions = {
    delete: deleteTest,
  clone: cloneTest,
  download: downloadTest,
  edit: editTest,
  import: importExcelTest,
};