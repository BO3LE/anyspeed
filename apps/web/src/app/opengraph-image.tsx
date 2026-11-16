import { ImageResponse } from "next/og";

export const alt = "AnySpeed — song recognition that still works when the song is sped up or slowed down";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpengraphImage() {
  const stars = [
    [90, 80], [210, 150], [330, 60], [470, 190], [610, 90], [760, 170], [880, 70], [1010, 150], [1110, 60],
    [150, 250], [400, 300], [700, 280], [960, 300],
  ];
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          background: "#FFFFFF",
          padding: 64,
          fontFamily: "sans-serif",
          color: "#191A23",
          position: "relative",
        }}
      >
        {stars.map(([x, y], i) => (
          <div
            key={i}
            style={{
              position: "absolute",
              left: x,
              top: y,
              width: i % 3 === 0 ? 14 : 9,
              height: i % 3 === 0 ? 14 : 9,
              borderRadius: 99,
              background: i % 4 === 0 ? "#B9FF66" : "#191A23",
              border: "2px solid #191A23",
              opacity: 0.55,
            }}
          />
        ))}
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <div
            style={{
              width: 72,
              height: 72,
              borderRadius: 20,
              background: "#B9FF66",
              border: "3px solid #191A23",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 6,
            }}
          >
            <div style={{ width: 22, height: 22, borderRadius: 99, background: "#F0418C", border: "3px solid #191A23" }} />
            <div
              style={{
                width: 0,
                height: 0,
                borderLeft: "13px solid transparent",
                borderRight: "13px solid transparent",
                borderBottom: "23px solid #2FA8C4",
              }}
            />
          </div>
          <div style={{ fontSize: 44, fontWeight: 700 }}>AnySpeed</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <div style={{ display: "flex", flexWrap: "wrap", fontSize: 82, fontWeight: 700, lineHeight: 1.08 }}>
            <span style={{ marginRight: 20 }}>Name that song —</span>
            <span style={{ background: "#B9FF66", borderRadius: 14, padding: "0 16px" }}>at any speed.</span>
          </div>
          <div style={{ fontSize: 32, color: "#4B4C57", display: "flex" }}>
            Classic Shazam-style hashing vs. PeakNetFP (ISMIR 2025), side by side, from 0.5× to 2×.
          </div>
        </div>
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            bottom: 0,
            height: 18,
            background: "#191A23",
            display: "flex",
          }}
        />
      </div>
    ),
    size,
  );
}
