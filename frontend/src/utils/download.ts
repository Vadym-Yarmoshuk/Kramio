import { ApiError, errorMessage } from '../api/client';

/**
 * Downloads a file from the API with extra headers (a plain link cannot send them, for
 * example the guest's X-Order-Token) and saves it under `filename`.
 */
export async function downloadFile(url: string, filename: string, headers: Record<string, string> = {}): Promise<void> {
  const response = await fetch(url, { credentials: 'same-origin', headers });
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    throw new ApiError(response.status, errorMessage(payload, response.statusText), payload);
  }
  const objectUrl = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = filename;
  link.click();
  // Give the browser time to start the download before the URL is released.
  setTimeout(() => URL.revokeObjectURL(objectUrl), 10_000);
}

/** "FV/1/2026" → "FV-1-2026.pdf", the same name the server sends. */
export const invoiceFilename = (number: string) => `${number.replaceAll('/', '-')}.pdf`;
