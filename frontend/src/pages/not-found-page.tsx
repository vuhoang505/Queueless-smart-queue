import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export function NotFoundPage() { return <main className="grid min-h-screen place-items-center p-6 text-center"><div><p className="text-8xl font-black text-gradient">404</p><h1 className="mt-4 text-2xl font-bold">Không tìm thấy trang</h1><p className="mt-2 text-muted-foreground">Đường dẫn có thể đã thay đổi hoặc không còn tồn tại.</p><Button asChild className="mt-6"><Link to="/">Về trang chủ</Link></Button></div></main>; }
