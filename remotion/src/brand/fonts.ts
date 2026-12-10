import { continueRender, delayRender, staticFile } from "remotion";
import { brand } from "./tokens";

function loadFont(family: string, source: string): void {
  const handle = delayRender(`Loading brand font ${family}`);
  const face = new FontFace(family, `url(${staticFile(source)})`);
  face
    .load()
    .then((loaded) => {
      (document.fonts as unknown as { add: (face: FontFace) => void }).add(loaded);
      continueRender(handle);
    })
    .catch((error) => {
      continueRender(handle);
      throw error;
    });
}

let started = false;

export function ensureBrandFonts(): void {
  if (started) {
    return;
  }
  started = true;
  loadFont(brand.typography.display.family, brand.typography.display.source);
  loadFont(brand.typography.text.family, brand.typography.text.source);
}
