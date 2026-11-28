/**
 * Product images have WebP renditions (backend catalog/renditions.py). `?w=` asks for the
 * smallest one at least that wide; the server sends the original when none exists.
 */
export const IMAGE_WIDTHS = [320, 640, 1280] as const;

export function imageUrl(url: string, width: number): string {
  return `${url}${url.includes('?') ? '&' : '?'}w=${width}`;
}

/** `srcset` for an <img>; pair it with `sizes` that describe the rendered width. */
export function imageSrcSet(url: string): string {
  return IMAGE_WIDTHS.map((width) => `${imageUrl(url, width)} ${width}w`).join(', ');
}
