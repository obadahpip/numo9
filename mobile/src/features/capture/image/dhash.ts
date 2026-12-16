// Y-02-T30: perceptual "difference hash" (dHash) of a receipt photo.
//
// The photo is shrunk to 9×8 grayscale (expo-image-manipulator renders it as PNG; png.ts decodes
// it); each of the 64 bits says whether a pixel is brighter than its right-hand neighbour. Two
// photos of the same receipt — another angle, light, crop or JPEG quality — differ in a few bits;
// different receipts in about half of them. `hammingDistance` counts the differing bits.
import type { GrayImage } from "./png";

export const HASH_WIDTH = 9;
export const HASH_HEIGHT = 8;
/** Bits that may differ for two photos to count as the same receipt (of 64). */
export const DUPLICATE_DISTANCE = 10;

/** 64-bit dHash as 16 hex characters. The image must be 9×8 (any other size is sampled). */
export function dHash(image: GrayImage): string {
  const { width, height, pixels } = image;
  if (!width || !height || pixels.length < width * height) throw new Error("empty image");
  const at = (x: number, y: number): number => {
    // Nearest sample of a 9×8 grid on any size (the manipulator already resized: identity).
    const sx = Math.min(width - 1, Math.floor(((x + 0.5) * width) / HASH_WIDTH));
    const sy = Math.min(height - 1, Math.floor(((y + 0.5) * height) / HASH_HEIGHT));
    return pixels[sy * width + sx]!;
  };
  let hex = "";
  for (let y = 0; y < HASH_HEIGHT; y += 1) {
    let byte = 0;
    for (let x = 0; x < HASH_WIDTH - 1; x += 1) {
      byte = (byte << 1) | (at(x, y) > at(x + 1, y) ? 1 : 0);
    }
    hex += byte.toString(16).padStart(2, "0");
  }
  return hex;
}

const NIBBLE_BITS = [0, 1, 1, 2, 1, 2, 2, 3, 1, 2, 2, 3, 2, 3, 3, 4];

/** Differing bits of two hex hashes of the same length (Infinity when they can't be compared). */
export function hammingDistance(a: string, b: string): number {
  if (a.length !== b.length || !/^[0-9a-f]+$/i.test(a) || !/^[0-9a-f]+$/i.test(b)) {
    return Number.POSITIVE_INFINITY;
  }
  let distance = 0;
  for (let i = 0; i < a.length; i += 1) {
    distance += NIBBLE_BITS[parseInt(a[i]!, 16) ^ parseInt(b[i]!, 16)]!;
  }
  return distance;
}
