import { ImageResponse } from "next/og";

export const alt = "PortfolioIQ. All your investments. One beautiful view.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function SocialImage() {
  return new ImageResponse(
    <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", alignItems: "flex-start",
      justifyContent: "center", background: "#FAF9F6", color: "#1A1D20", padding: "80px", gap: "24px" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "18px", color: "#2D5A3C", fontSize: "37px", fontWeight: 700 }}>
        <div style={{ display: "flex", alignItems: "flex-end", gap: "5px", height: "61px", width: "61px",
          padding: "12px", background: "#D8E8DC", borderRadius: "15px" }}>
          {[15, 24, 19, 34].map((height) => <div key={height} style={{ width: "6px", height, borderRadius: "3px", background: "#2D5A3C" }}/>)}
        </div>
        PortfolioIQ
      </div>
      <div style={{ display: "flex", flexDirection: "column", fontSize: "76px", fontWeight: 700, lineHeight: 1.06, letterSpacing: "-3px" }}>
        <span>All your investments.</span><span style={{ color: "#2D5A3C" }}>One beautiful view.</span>
      </div>
    </div>, size,
  );
}
