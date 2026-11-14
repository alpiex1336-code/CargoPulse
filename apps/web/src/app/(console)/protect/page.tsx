import Link from "next/link";
import { Information } from "@/components/information";
import { ProtectAnalysis } from "@/components/analysis";
export const dynamic = "force-dynamic";
export default function Page() {
 return process.env.APP_ENV === "development" ? <><ProtectAnalysis /><Link className="button" href="/protect/sandbox">Legacy development sandbox / 舊版開發沙盒</Link></> : <Information kind="protect" />;
}
