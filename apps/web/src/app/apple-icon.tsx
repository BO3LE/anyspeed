import { ImageResponse } from "next/og";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

/** Home-screen icon: the ● and ▲ of the two engines on the lime tile. */
export default function AppleIcon() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: 14,
          background: "#B9FF66",
        }}
      >
        <div style={{ width: 58, height: 58, borderRadius: 99, background: "#F0418C", border: "6px solid #191A23", marginTop: 34 }} />
        <div
          style={{
            width: 0,
            height: 0,
            borderLeft: "36px solid transparent",
            borderRight: "36px solid transparent",
            borderBottom: "62px solid #2FA8C4",
            marginBottom: 34,
            display: "flex",
          }}
        />
      </div>
    ),
    size,
  );
}
