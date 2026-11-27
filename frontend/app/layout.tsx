import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Ask your PDFs",
  description: "Upload PDF documents and ask questions. Answers cite the document and page.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
