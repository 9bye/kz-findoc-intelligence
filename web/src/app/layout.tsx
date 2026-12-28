import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "KZ FinDoc Intelligence — Invoice, Contract & RAG Engine",
  description:
    "Kazakhstan FinTech document intelligence dashboard: structured extraction, BIN/IBAN/VAT compliance, HITL review, and grounded Hybrid RAG Q&A powered by FastAPI, Neon pgvector, and Gemini API.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#070c16] text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
