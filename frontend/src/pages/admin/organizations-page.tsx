import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building, Plus } from "lucide-react";
import { adminApi } from "@/services/endpoints";
import { PageHeading } from "@/components/admin/page-heading";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { EmptyState, ErrorState, PageLoader } from "@/components/ui/feedback";
import { toast } from "@/stores/toast";

export function OrganizationsPage() {
  const client = useQueryClient(); const [open, setOpen] = useState(false); const [name, setName] = useState(""); const [slug, setSlug] = useState("");
  const organizations = useQuery({ queryKey: ["organizations"], queryFn: adminApi.organizations });
  const create = useMutation({ mutationFn: () => adminApi.createOrganization({ name, slug, active: true }), onSuccess: () => { setOpen(false); setName(""); setSlug(""); toast({ type: "success", title: "Đã tạo tổ chức" }); void client.invalidateQueries({ queryKey: ["organizations"] }); } });
  if (organizations.isLoading) return <PageLoader />; if (organizations.isError) return <ErrorState error={organizations.error} />;
  return <div><PageHeading eyebrow="SUPER ADMIN" title="Tổ chức" description="Quản lý tenant và ranh giới dữ liệu độc lập." actions={<Button onClick={() => setOpen(true)}><Plus className="size-4" />Thêm tổ chức</Button>} /><Card className="mt-7"><CardContent className="pt-5">{!organizations.data?.items.length ? <EmptyState /> : <div className="divide-y">{organizations.data.items.map((org) => <div key={org.id} className="flex items-center gap-4 py-4"><span className="grid size-11 place-items-center rounded-xl bg-primary/10 text-primary"><Building /></span><div className="flex-1"><p className="font-bold">{org.name}</p><p className="text-sm text-muted-foreground">/{org.slug}</p></div><Badge>{org.active ? "Hoạt động" : "Đã khóa"}</Badge></div>)}</div>}</CardContent></Card><Dialog open={open} onOpenChange={setOpen}><DialogContent><DialogTitle>Thêm tổ chức</DialogTitle><DialogDescription>Slug phải là duy nhất và không nên thay đổi sau khi vận hành.</DialogDescription><form className="mt-5 space-y-4" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}><label className="block text-sm font-semibold">Tên tổ chức<Input className="mt-2" required value={name} onChange={(e) => setName(e.target.value)} /></label><label className="block text-sm font-semibold">Slug<Input className="mt-2" required pattern="[a-z0-9-]+" value={slug} onChange={(e) => setSlug(e.target.value.toLowerCase())} /></label><Button className="w-full" type="submit" loading={create.isPending}>Tạo tổ chức</Button></form></DialogContent></Dialog></div>;
}
