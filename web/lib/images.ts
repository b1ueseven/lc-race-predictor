// Shrink a photo in the browser before upload, so banners and logos stay small in the database.

export type ImageKind = "banner" | "logo";

const SIZES: Record<ImageKind, { w: number; h: number; square: boolean }> = {
  banner: { w: 2400, h: 1600, square: false },  // fits inside 2400 x 1600, keeps its shape (room to zoom in)
  logo: { w: 400, h: 400, square: true },       // centre square crop
};

function load(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("That file isn't an image this browser can open.")); };
    img.src = url;
  });
}

function toBlob(canvas: HTMLCanvasElement, type: string, quality: number): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
}

export async function prepareImage(file: File, kind: ImageKind): Promise<Blob> {
  if (!file.type.startsWith("image/")) throw new Error("Choose a PNG, JPEG or WebP image.");
  const img = await load(file);
  const { w, h, square } = SIZES[kind];
  let sx = 0, sy = 0, sw = img.naturalWidth, sh = img.naturalHeight;
  if (square) {
    const side = Math.min(sw, sh);
    sx = (sw - side) / 2; sy = (sh - side) / 2; sw = sh = side;
  }
  const scale = Math.min(1, w / sw, h / sh);
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(sw * scale));
  canvas.height = Math.max(1, Math.round(sh * scale));
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("This browser can't resize images.");
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(img, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
  // Logos keep transparency (PNG/WebP); banners are photos (WebP, else JPEG).
  const blob = (await toBlob(canvas, "image/webp", 0.86))
    ?? (await toBlob(canvas, kind === "logo" ? "image/png" : "image/jpeg", 0.86));
  if (!blob || !/image\/(webp|png|jpeg)/.test(blob.type)) {
    return (await toBlob(canvas, "image/png", 1)) as Blob;
  }
  return blob;
}

export const imageUrl = (kind: ImageKind, version: number | null | undefined) =>
  `/api/team/images/${kind}?v=${version ?? 0}`;
