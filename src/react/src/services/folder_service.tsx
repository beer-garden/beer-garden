import { FolderData, FolderFile } from "../models/models";
import { GetAuthHeaders } from "./token_service";
import { GetBaseURL } from "./util_service";

export const GetFolder = async (path?: string): Promise<FolderData> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");

  let fetch_url = `${GetBaseURL()}/api/vbeta/directory`;
  if (path) {
    fetch_url = `${GetBaseURL()}/api/vbeta/directory/${encodeURIComponent(path)}`;
  }
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "GET",
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    throw new Error(`HTTP error: Status ${response.status}`);
  }
  const data = (await response.json()) as FolderData;
  return data;
};

export const DeleteFolderFile = async (path: string): Promise<void> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");
  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/${encodeURIComponent(path)}`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "DELETE",
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    throw new Error(`HTTP error: Status ${response.status}`);
  }
};

export const CopyFolderFile = async (path: string): Promise<FolderFile> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");

  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/copy/${encodeURIComponent(path)}`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "GET",
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    throw new Error(`HTTP error: Status ${response.status}`);
  }
  const data = (await response.json()) as FolderFile;
  return data;
};

export const CreateFolderFile = async (
  isDir: boolean,
  path: string,
  name: string,
  content?: string,
): Promise<FolderFile> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");

  const fetch_url = `${GetBaseURL()}/api/vbeta/directory`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "POST",
    body: JSON.stringify({
      isDir: isDir,
      path: path,
      name: name,
      content: content,
    }),
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    throw new Error(`HTTP error: Status ${response.status}`);
  }
  const data = (await response.json()) as FolderFile;
  return data;
};
