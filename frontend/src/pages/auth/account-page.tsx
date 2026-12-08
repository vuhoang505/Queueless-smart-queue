import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { PageHeading } from "@/components/admin/page-heading";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { authApi } from "@/services/endpoints";
import { useAuthStore } from "@/stores/auth";
import { toast } from "@/stores/toast";

export function AccountPage() {
  const user = useAuthStore((state) => state.user);
  const clearSession = useAuthStore((state) => state.clearSession);
  const navigate = useNavigate();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const mismatch = confirmation.length > 0 && confirmation !== newPassword;

  const change = useMutation({
    mutationFn: () => authApi.changePassword(currentPassword, newPassword),
    onSuccess: ({ message }) => {
      clearSession();
      navigate("/dang-nhap", { replace: true });
      toast({ type: "success", title: message });
    },
  });

  return (
    <div className="max-w-xl">
      <PageHeading eyebrow="TÀI KHOẢN" title="Đổi mật khẩu" description={user?.email ?? ""} />
      <Card className="mt-6 p-6">
        <form className="space-y-4" onSubmit={(event) => {
          event.preventDefault();
          if (!mismatch && confirmation === newPassword && !change.isPending) change.mutate();
        }}>
          <label className="block text-sm font-semibold">
            Mật khẩu hiện tại
            <Input className="mt-2" type="password" autoComplete="current-password" required minLength={8} maxLength={256} value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} />
          </label>
          <label className="block text-sm font-semibold">
            Mật khẩu mới (ít nhất 12 ký tự)
            <Input className="mt-2" type="password" autoComplete="new-password" required minLength={12} maxLength={256} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} />
          </label>
          <label className="block text-sm font-semibold">
            Nhập lại mật khẩu mới
            <Input className="mt-2" type="password" autoComplete="new-password" required minLength={12} maxLength={256} value={confirmation} onChange={(event) => setConfirmation(event.target.value)} aria-invalid={mismatch} />
          </label>
          {mismatch && <p role="alert" className="text-sm text-red-600">Mật khẩu xác nhận chưa khớp.</p>}
          {change.isError && <p role="alert" className="text-sm text-red-600">{change.error.message}</p>}
          <p className="text-sm text-muted-foreground">Bạn sẽ đăng nhập lại sau khi đổi mật khẩu.</p>
          <Button type="submit" loading={change.isPending} disabled={newPassword.length < 12 || confirmation !== newPassword}>Lưu mật khẩu</Button>
        </form>
      </Card>
    </div>
  );
}
