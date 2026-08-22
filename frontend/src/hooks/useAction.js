import { useCallback, useState } from 'react';
import { toast } from '../components/Toaster.jsx';

// Hook gói một hành động async (thêm / sửa / xóa / chạy task…):
// chạy fn, tự toast thành công / lỗi và track key đang chạy để disable nút.
//
// Trang chỉ khai báo "làm gì + thông báo gì" (SRP) — try/catch, toast, pending do hook lo.
// Dùng:
//   const { run, pending } = useAction();
//   run(member.id, () => api.deleteMember(member.id), {
//     success: 'Đã xóa thành viên',
//     error: 'Không xóa được thành viên',
//     then: q.reload,
//   });
export function useAction() {
  const [pending, setPending] = useState(null);

  const run = useCallback(async (key, fn, { success, error, then } = {}) => {
    setPending(key);
    try {
      const result = await fn();
      if (success) {
        toast.success(typeof success === 'function' ? success(result) : success);
      }
      then?.(result);
      return result;
    } catch (err) {
      toast.error(error ? `${error}: ${err.message}` : err.message);
      return undefined;
    } finally {
      setPending(null);
    }
  }, []);

  return { run, pending };
}
