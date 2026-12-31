import {
  faExclamationCircle,
  faRunning,
  faXmark,
} from "@fortawesome/free-solid-svg-icons";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import Editor, { OnChange, OnMount } from "@monaco-editor/react";
import {
  Alert,
  Box,
  Breadcrumbs,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormLabel,
  Grid,
  Skeleton,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { ChangeEvent, useEffect, useRef, useState } from "react";

import { System } from "../models/brewtils-types";
import { FolderFile } from "../models/models";
import { useConfirmDialog } from "../providers/ConfirmDialogProvider";
import { useSnackbar } from "../providers/SnackbarProvider";
import {
  CopyFolderFile,
  CreateFolderFile,
  GetFolderFile,
  UpdateFolderFile,
} from "../services/folder_service";
import {
  FAIcon,
  GetBreadcrumbs,
  GetFileNameFromPath,
} from "../services/util_service";
import AccessButton from "./AccessButton";

function PluginFileManagerFolderFile({
  isEdit,
  isDir,
  isRunning,
  folderPath,
  isVisible = false,
  newFolderFileName,
  associatedSystem,
  onClose,
  onUpdate,
}: {
  isEdit: boolean;
  isDir: boolean;
  isRunning: boolean;
  folderPath: string;
  isVisible: boolean;
  newFolderFileName?: string;
  associatedSystem?: System;
  onClose: () => void;
  onUpdate: () => void;
}) {
  const showSnackbar = useSnackbar();
  const showConfirmDialog = useConfirmDialog();
  const [folderFileName, setFolderFileName] = useState<string>(
    newFolderFileName ?? "",
  );
  const [fileContent, setFileContent] = useState<string>("");
  const fileContentRef = useRef<string>("");
  const [hideContent, setHideContent] = useState<boolean>(false);
  const [hasChanged, setHasChanged] = useState(false);
  const contentHashRef = useRef<string | null>(null);
  const nameRef = useRef<string>(newFolderFileName ?? "");
  const editorRef = useRef<any | null>(null);
  const [alertItem, setAlertItem] = useState<string | undefined>(undefined);
  const [loading, setLoading] = useState<boolean>(true);

  async function hashText(text: string) {
    const encoder = new TextEncoder();
    const data = encoder.encode(text);
    const hashBuffer = await crypto.subtle.digest("SHA-256", data);
    const hashArray = Array.from(new Uint8Array(hashBuffer));
    return hashArray.map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  const validateChanges = () => {
    if (folderFileName) {
      setAlertItem(undefined);
    }

    if (nameRef.current != folderFileName) {
      setHasChanged(true);
    } else {
      hashText(fileContentRef.current)
        .then((hash) => {
          if (contentHashRef.current != hash) {
            setHasChanged(true);
          } else {
            setHasChanged(false);
          }
        })
        .catch((error) => {
          console.error("Unable to hash content:", error);
        });
    }
  };

  const handleEditorOnChange: OnChange = (value: string | undefined) => {
    setFileContent(value ?? "");
    fileContentRef.current = value ?? "";
  };

  const handleEditorDidMount: OnMount = (editor) => {
    editorRef.current = editor;
    editor.onDidBlurEditorWidget(() => {
      validateChanges();
    });
  };

  useEffect(() => {
    if (!contentHashRef.current) {
      hashText("")
        .then((hash) => {
          contentHashRef.current = hash;
          setHasChanged(false);
        })
        .catch((error) => {
          console.error("Unable to hash content:", error);
        });
    }
    // Set a timer to trigger after 800ms of inactivity
    const timeoutId = setTimeout(() => {
      validateChanges();
    }, 800);

    // Cancel the timer if activity before 800ms
    return () => clearTimeout(timeoutId);
  }, [fileContent, folderFileName]);

  const loadFolderFile = () => {
    if (newFolderFileName) {
      setFolderFileName(newFolderFileName);
      nameRef.current = newFolderFileName;
      setLoading(false);
    } else if (isEdit) {
      setLoading(true);
      GetFolderFile(folderPath)
        .then((folderFile: FolderFile) => {
          setFolderFileName(folderFile.name);
          nameRef.current = folderFile.name;
          if (typeof folderFile.content === "string") {
            setFileContent(folderFile.content);
            fileContentRef.current = folderFile.content;
            hashText(folderFile.content)
              .then((hash) => {
                contentHashRef.current = hash;
                setHasChanged(false);
              })
              .catch((error) => {
                console.error("Unable to hash content:", error);
              });
          } else {
            //Hide the content field and set to rename mode
            setHideContent(true);
          }
          setLoading(false);
        })
        .catch((error) => {
          showSnackbar({
            severity: "error",
            summary: "Error",
            detail: `Error fetching folder or file: ${error}`,
            life: 3000,
          });
        });
    } else {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isVisible) {
      loadFolderFile();
    }
  }, [isVisible]);

  function handleUpdate() {
    UpdateFolderFile(folderPath, folderFileName, fileContent)
      .then((newFile: FolderFile) => {
        showSnackbar({
          severity: "info",
          summary: `Updated ${newFile.isDir ? "Folder" : "File"}`,
          detail: `Updated ${newFile.isDir ? "Folder" : "File"} ${newFile.name}`,
          life: 3000,
        });
        setFolderFileName("");
        setFileContent("");
        onUpdate();
        onClose();
      })
      .catch((error) => {
        showSnackbar({
          severity: "error",
          summary: "Error",
          detail: `Error updating ${isDir ? "Folder" : "File"}: ${error}`,
          life: 3000,
        });
      });
  }

  function handleSubmit() {
    if (folderFileName) {
      if (newFolderFileName) {
        const fileName = GetFileNameFromPath(folderPath);
        CopyFolderFile(folderPath, folderFileName)
          .then((newFile) => {
            showSnackbar({
              severity: "info",
              summary: `Copied ${newFile.isDir ? "Folder" : "File"}`,
              detail: `Copied ${fileName} to ${newFile.name}`,
              life: 3000,
            });
            setFolderFileName("");
            setFileContent("");
            onUpdate();
            onClose();
          })
          .catch((error: any) => {
            showSnackbar({
              severity: "error",
              summary: "Error",
              detail: `Error copying ${isDir ? "Folder" : "File"}: ${error}`,
              life: 3000,
            });
          });
      } else if (isEdit) {
        if (hasChanged) {
          showConfirmDialog({
            accept: () => {
              handleUpdate();
            },
            message: `${isRunning ? "Change may impact a running plugin. " : ""} Are you sure you want to submit ${isDir ? "folder" : "file"} '${folderFileName}'?`,
            header: `${isRunning ? "Running Plugin" : "Confirmation"}`,
          });
        } else {
          handleUpdate();
        }
      } else {
        CreateFolderFile(folderPath, folderFileName, fileContent)
          .then((newFile: FolderFile) => {
            showSnackbar({
              severity: "info",
              summary: `Created ${newFile.isDir ? "Folder" : "File"}`,
              detail: `Created ${newFile.isDir ? "Folder" : "File"} ${newFile.name}`,
              life: 3000,
            });
            setFolderFileName("");
            setFileContent("");
            onUpdate();
            onClose();
          })
          .catch((error) => {
            showSnackbar({
              severity: "error",
              summary: "Error",
              detail: `Error creating ${isDir ? "Folder" : "File"}: ${error}`,
              life: 3000,
            });
          });
      }
    } else {
      setAlertItem("Missing required field: Name");
    }
  }

  return (
    <Dialog
      data-testid="modify-folder-file-dialog"
      open={isVisible}
      onClose={onClose}
      fullWidth={true}
      maxWidth="md"
      aria-labelledby="modify-folder-file-dialog-title"
    >
      <DialogTitle id="modify-folder-file-dialog-title">
        <Grid container>
          <Grid size="grow">
            <span>
              {hideContent
                ? "Rename"
                : newFolderFileName
                  ? "Duplicate"
                  : isEdit
                    ? "Edit"
                    : "Create"}{" "}
              {isDir ? "Folder" : "File"}
            </span>
          </Grid>
          <Grid>
            <AccessButton
              sx={{ mr: 2 }}
              onClick={onClose}
              aria-label="Close dialog"
            >
              <FontAwesomeIcon icon={faXmark} />
            </AccessButton>
          </Grid>
        </Grid>
      </DialogTitle>
      <DialogContent dividers>
        {loading ? (
          <>
            <Skeleton width="100%" height="100px"></Skeleton>
            <Skeleton width="100%" height="400px"></Skeleton>
          </>
        ) : (
          <>
            <Grid container>
              <Grid size="grow">
                <Stack direction="row">
                  <Breadcrumbs sx={{ pb: 1, width: "fit-content" }}>
                    {GetBreadcrumbs(folderPath).map((segment) => (
                      <Typography component="h4" sx={{ fontWeight: "bold" }}>
                        {segment.name}
                      </Typography>
                    ))}
                  </Breadcrumbs>
                  {isRunning && (
                    <Tooltip
                      title={`Running Plugin ${associatedSystem?.namespace} / ${associatedSystem?.name} (${associatedSystem?.version})`}
                    >
                      <FAIcon icon={faRunning} sx={{ ml: 1 }} />
                    </Tooltip>
                  )}
                </Stack>
              </Grid>
              <Grid>
                {hasChanged && (
                  <Typography>
                    <FontAwesomeIcon icon={faExclamationCircle} /> Change
                    Detected
                  </Typography>
                )}
              </Grid>
            </Grid>

            {alertItem && <Alert severity="error">{alertItem}</Alert>}
            <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
              <FormLabel sx={{ fontWeight: "bold" }} htmlFor="folderFileName">
                Name
              </FormLabel>
              <TextField
                required
                id="folderFileName"
                type="text"
                sx={{ mb: 1 }}
                value={folderFileName}
                onChange={(e: ChangeEvent<HTMLInputElement>) =>
                  setFolderFileName(e.target.value)
                }
              />
              {!isDir && !newFolderFileName && !hideContent && (
                <>
                  <FormLabel
                    sx={{ fontWeight: "bold" }}
                    onClick={() => editorRef.current?.focus()}
                  >
                    File Contents
                  </FormLabel>
                  <Box sx={{ border: "1px solid grey" }}>
                    <Editor
                      height="50vh"
                      path={nameRef.current}
                      value={fileContent}
                      onChange={handleEditorOnChange}
                      onMount={handleEditorDidMount}
                      options={{
                        ariaLabel: "File Content",
                      }}
                    />
                  </Box>
                </>
              )}
            </Box>
          </>
        )}
      </DialogContent>
      <DialogActions>
        <>
          <AccessButton onClick={onClose} label="Close">
            Close
          </AccessButton>
          <AccessButton
            data-testid={`submit-btn-dialog`}
            color="error"
            onClick={handleSubmit}
            label="Submit"
            permission="GARDEN_ADMIN"
          >
            Submit
          </AccessButton>
        </>
      </DialogActions>
    </Dialog>
  );
}

export default PluginFileManagerFolderFile;
