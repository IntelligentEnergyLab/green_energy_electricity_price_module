import type { Metadata } from "next";
import "./globals.css";
import "./modules.css";

export const metadata: Metadata = {
  title: "绿契 · 绿证与绿电合同权益链",
  description: "模块6：绿证、绿电合同、交付、核销和证据链全生命周期管理演示。",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="zh-CN"><body>{children}</body></html>;
}
