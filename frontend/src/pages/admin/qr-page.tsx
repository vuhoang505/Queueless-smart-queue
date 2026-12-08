import { useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { Download, Printer, QrCode } from "lucide-react";
import { adminApi } from "@/services/endpoints";
import { PageHeading } from "@/components/admin/page-heading";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";

export function QrPage() {
  const [branchId, setBranchId] = useState(""); const qrRef = useRef<HTMLDivElement>(null);
  const branches = useQuery({ queryKey: ["admin-branches"], queryFn: adminApi.branches });
  if (branches.isLoading) return <PageLoader />; if (branches.isError) return <ErrorState error={branches.error} />;
  const branch = branches.data?.items.find((item) => item.id === branchId); const url = branch ? `${location.origin}/chi-nhanh/${branch.id}` : "";
  const download = () => { const svg = qrRef.current?.querySelector("svg"); if (!svg || !branch) return; const blob = new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml" }); const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = `qr-${branch.name}.svg`; link.click(); URL.revokeObjectURL(link.href); };
  return <div><PageHeading eyebrow="TRUY CẬP NHANH" title="Mã QR chi nhánh" description="Khách quét mã để mở đúng trang chi nhánh và chọn dịch vụ." /><div className="mt-7 grid gap-5 lg:grid-cols-[.6fr_.4fr]"><Card className="p-6"><label className="text-sm font-semibold">Chi nhánh<Select className="mt-2" value={branchId} onChange={(e) => setBranchId(e.target.value)}><option value="">Chọn chi nhánh</option>{branches.data?.items.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select></label>{branch && <div className="mt-5 rounded-xl bg-muted p-4 text-sm break-all">{url}</div>}</Card><Card className="grid min-h-80 place-items-center p-6">{branch ? <div className="qr-print-poster text-center" ref={qrRef}><div className="inline-block rounded-2xl bg-white p-5"><QRCodeSVG value={url} size={220} level="H" marginSize={1} /></div><h2 className="mt-4 text-xl font-bold">{branch.name}</h2><p className="mt-1 text-sm text-muted-foreground">Quét để lấy số trực tuyến</p><div className="mt-5 flex justify-center gap-2 print:hidden"><Button variant="outline" onClick={download}><Download className="size-4" />Tải SVG</Button><Button onClick={() => window.print()}><Printer className="size-4" />In</Button></div></div> : <EmptyState title="Chọn một chi nhánh" description="Mã QR sẽ được tạo từ liên kết công khai thực tế." />}</Card></div></div>;
}
