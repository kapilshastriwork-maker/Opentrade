import { TrendingUp } from "lucide-react";

export default function Home() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-8">
      <TrendingUp className="h-10 w-10" aria-hidden />
      <h1 className="text-3xl font-semibold">Opentrade</h1>
      <p className="text-sm text-neutral-500">
        Market simulation and trading analysis dashboard.
      </p>
    </main>
  );
}
