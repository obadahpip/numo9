// Y-02-T30: ImageOps on the device — expo-image-manipulator renders, expo-file-system measures and
// deletes. (Jest passes its own ImageOps; nothing here runs in tests.)
import { File } from "expo-file-system";
import { SaveFormat, manipulateAsync, type Action } from "expo-image-manipulator";

import type { ImageAction, ImageOps } from "./processImage";

function toAction(action: ImageAction): Action {
  if ("crop" in action) return { crop: action.crop };
  if ("rotate" in action) return { rotate: action.rotate };
  return { resize: action.resize };
}

export const expoImageOps: ImageOps = {
  async render(uri, actions, options) {
    const result = await manipulateAsync(uri, actions.map(toAction), {
      format: options.format === "png" ? SaveFormat.PNG : SaveFormat.JPEG,
      compress: options.quality,
      base64: options.base64 ?? false,
    });
    return {
      uri: result.uri,
      width: result.width,
      height: result.height,
      ...(result.base64 ? { base64: result.base64 } : {}),
    };
  },
  async sizeOf(uri) {
    return new File(uri).size;
  },
  remove(uri) {
    try {
      const file = new File(uri);
      if (file.exists) file.delete();
    } catch {
      // a temporary file the OS may already have cleaned
    }
  },
};
