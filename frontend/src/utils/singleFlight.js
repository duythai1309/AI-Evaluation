// Gộp nhiều lời gọi đồng thời vào một lần chạy duy nhất.
// Cần cho refresh token: nhiều widget cùng nhận 401 sẽ bắn nhiều lần refresh
// và xoay token đè nhau, khiến phiên bị thu hồi oan.
export function singleFlight(fn) {
  let pending = null;
  return (...args) => {
    if (!pending) {
      pending = Promise.resolve()
        .then(() => fn(...args))
        .finally(() => {
          pending = null;
        });
    }
    return pending;
  };
}
