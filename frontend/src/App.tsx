import { ErrorBoundary } from "./components/ErrorBoundary";
import { Header } from "./components/Header";
import { HomePage } from "./components/HomePage";
import { SessionPage } from "./components/SessionPage";
import { useHashRoute } from "./lib/hooks";

export default function App() {
  const [route, navigate] = useHashRoute();
  const resetKey = route.page === "home" ? "home" : `${route.id}/${route.tab ?? ""}`;
  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        <ErrorBoundary resetKey={resetKey}>
          {route.page === "home" ? (
            <HomePage navigate={navigate} />
          ) : (
            <SessionPage key={route.id} id={route.id} tab={route.tab} sub={route.sub} navigate={navigate} />
          )}
        </ErrorBoundary>
      </main>
      <footer className="border-t border-line py-4 text-center text-xs text-ink-3">
        Every decision is rule-based and explained — no black box, no AI model reading your data.
      </footer>
    </div>
  );
}
