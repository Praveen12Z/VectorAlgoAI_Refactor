import "@fontsource-variable/inter";
import "./globals.css";
export const metadata = {
  title: "Strategy Lab | VectorAlgoAI",
  description: "Explore recorded strategy tests and simulate trading rules.",
  robots: { index: false, follow: false },
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
