import { Information } from "@/components/information";
import { ProtectSandbox } from "@/components/protect";

export const dynamic = "force-dynamic";

export default function Page() {
  return process.env.APP_ENV === "development" ? <ProtectSandbox /> : <Information kind="protect" />;
}
