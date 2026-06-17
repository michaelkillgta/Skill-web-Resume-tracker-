import "./globals.css";

export const metadata = {
  title: "Intelligent Candidate Discovery RAG Dashboard",
  description: "Multi-Agent Hybrid Graph architecture for semantic recruitment search, using Docling, SQLite, and NetworkX.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <head>
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
      </head>
      <body>{children}</body>
    </html>
  );
}
