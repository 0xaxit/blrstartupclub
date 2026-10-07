import { IndiranagarViewer } from "@/components/indiranagar/indiranagar-viewer";

const Home = () => (
  <main className="group bg-background text-foreground relative flex h-dvh w-full flex-col">
    <header className="pointer-events-none absolute top-0 left-0 z-10 p-6 group-has-[[data-explore]]:hidden sm:p-10">
      <p className="text-muted text-xs font-medium tracking-widest uppercase">
        blr startup club · district 01
      </p>
      <h1 className="mt-2 text-5xl font-black tracking-tight sm:text-7xl">
        Indiranagar
      </h1>
      <p className="text-muted mt-3 max-w-xs text-sm leading-6">
        Bengaluru&apos;s startup mile — rain-tree avenues, the Purple Line
        overhead, and the offices of six homegrown companies.
      </p>
    </header>
    <IndiranagarViewer />
  </main>
);

export default Home;
