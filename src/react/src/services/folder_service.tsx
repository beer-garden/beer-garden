import { FolderData, FolderFile } from "../models/models";
import { GetAuthHeaders } from "./token_service";
import { GetBaseURL } from "./util_service";

export const UploadFile = async (
  path: string,
  selectedFile: File,
): Promise<FolderFile> => {
  const headers = GetAuthHeaders();
  // headers.append("Content-Type", "application/json");

  const formData = new FormData();
  formData.append("path", path);
  formData.append("file", selectedFile);
  console.log(formData);

  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/upload`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "POST",
    body: formData,
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    let errorMsg = null;
    try {
      const errorData = await response.json();
      errorMsg = errorData.message;
    } catch (err) {
      console.error(err);
    }
    throw new Error(errorMsg || `HTTP error: Status ${response.status}`);
  }
  const data = (await response.json()) as FolderFile;
  return data;
};

export const GetRootFolder = async (): Promise<FolderData> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");

  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/list`;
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

export const GetFolder = async (
  path?: string,
  pluginFolder?: string,
): Promise<FolderData> => {
  if (path === undefined && pluginFolder === undefined) {
    return GetRootFolder();
  }

  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");

  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/list`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "POST",
    body: JSON.stringify({
      path: path,
      plugin_folder: pluginFolder,
    }),
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    throw new Error(`HTTP error: Status ${response.status}`);
  }
  const data = (await response.json()) as FolderData;
  return data;
};

export const GetFolderFile = async (
  path: string,
  name?: string,
): Promise<FolderFile> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");

  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/file`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "POST",
    body: JSON.stringify({
      path: path,
      name: name,
    }),
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    throw new Error(`HTTP error: Status ${response.status}`);
  }
  const data = (await response.json()) as FolderFile;
  return data;
};

export const DeleteFolderFile = async (path: string): Promise<void> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");
  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/delete`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "POST",
    body: JSON.stringify({
      path: path,
    }),
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    throw new Error(`HTTP error: Status ${response.status}`);
  }
};

export const CopyFolderFile = async (
  path: string,
  name: string,
): Promise<FolderFile> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");

  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/copy`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "POST",
    body: JSON.stringify({
      path: path,
      name: name,
    }),
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    let errorMsg = null;
    try {
      const errorData = await response.json();
      errorMsg = errorData.message;
    } catch (err) {
      console.error(err);
    }
    throw new Error(errorMsg || `HTTP error: Status ${response.status}`);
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
    let errorMsg = null;
    try {
      const errorData = await response.json();
      errorMsg = errorData.message;
    } catch (err) {
      console.error(err);
    }
    throw new Error(errorMsg || `HTTP error: Status ${response.status}`);
  }
  const data = (await response.json()) as FolderFile;
  return data;
};

export const UpdateFolderFile = async (
  path: string,
  name: string,
  content?: string,
): Promise<FolderFile> => {
  const headers = GetAuthHeaders();
  headers.append("Content-Type", "application/json");

  const fetch_url = `${GetBaseURL()}/api/vbeta/directory/file`;
  const response = await fetch(fetch_url, {
    headers: headers,
    method: "PUT",
    body: JSON.stringify({
      path: path,
      name: name,
      content: content,
    }),
  });
  if (!response.ok) {
    // Handle non-OK responses (e.g., 404, 500)
    let errorMsg = null;
    try {
      const errorData = await response.json();
      errorMsg = errorData.message;
    } catch (err) {
      console.error(err);
    }
    throw new Error(errorMsg || `HTTP error: Status ${response.status}`);
  }
  const data = (await response.json()) as FolderFile;
  return data;
};
