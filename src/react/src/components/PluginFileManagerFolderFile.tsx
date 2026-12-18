import {
  faExclamationCircle,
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
  TextField,
  Typography,
} from "@mui/material";
import { ChangeEvent, useEffect, useRef, useState } from "react";

import { FolderFile } from "../models/models";
import { useConfirmDialog } from "../providers/ConfirmDialogProvider";
import { useSnackbar } from "../providers/SnackbarProvider";
import {
  CreateFolderFile,
  GetFolderFile,
  UpdateFolderFile,
} from "../services/folder_service";
import { GetBreadcrumbs } from "../services/util_service";
import AccessButton from "./AccessButton";

function PluginFileManagerFolderFile({
  isEdit,
  isDir,
  folderPath,
  isVisible = false,
  onClose,
  onUpdate,
}: {
  isEdit: boolean;
  isDir: boolean;
  folderPath: string;
  isVisible: boolean;
  onClose: () => void;
  onUpdate: () => void;
}) {
  const showSnackbar = useSnackbar();
  const showConfirmDialog = useConfirmDialog();
  const [folderFileName, setFolderFileName] = useState<string>("");
  const [fileContent, setFileContent] = useState<string>("");
  const [hasChanged, setHasChanged] = useState(false);
  const contentHashRef = useRef<string | null>(null);
  const nameRef = useRef<string>("");
  const [alertItem, setAlertItem] = useState<string | undefined>(undefined);
  const [language, setLanguage] = useState<string>("plaintext");

  async function hashText(text: string) {
    const encoder = new TextEncoder();
    const data = encoder.encode(text);
    const hashBuffer = await crypto.subtle.digest("SHA-256", data);
    const hashArray = Array.from(new Uint8Array(hashBuffer));
    return hashArray.map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  const evalLanguage = (name: string) => {
    if (name.endsWith(".py")) {
      setLanguage("python");
    } else {
      setLanguage("plaintext");
    }
  };

  const validateChanges = () => {
    if (folderFileName) {
      setAlertItem(undefined);
      evalLanguage(folderFileName);
    }

    if (nameRef.current != folderFileName) {
      setHasChanged(true);
    } else {
      hashText(fileContent)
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
  };

  const handleEditorDidMount: OnMount = (editor) => {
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
    if (isEdit) {
      GetFolderFile(folderPath)
        .then((folderFile: FolderFile) => {
          setFolderFileName(folderFile.name);
          evalLanguage(folderFile.name);
          nameRef.current = folderFile.name;
          if (folderFile.content) {
            setFileContent(folderFile.content);
            hashText(folderFile.content)
              .then((hash) => {
                contentHashRef.current = hash;
                setHasChanged(false);
              })
              .catch((error) => {
                console.error("Unable to hash content:", error);
              });
          }
        })
        .catch((error) => {
          showSnackbar({
            severity: "error",
            summary: "Error",
            detail: `Error fetching folder or file: ${error}`,
            life: 3000,
          });
        });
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
          summary: `Updated ${isDir ? "Folder" : "File"}`,
          detail: `Updated ${isDir ? "Folder" : "File"} ${newFile.name}`,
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
      if (isEdit) {
        if (hasChanged) {
          showConfirmDialog({
            accept: () => {
              handleUpdate();
            },
            message: `Are you sure you want to submit ${isDir ? "folder" : "file"} '${folderFileName}'?`,
            header: "Confirmation",
          });
        } else {
          handleUpdate();
        }
      } else {
        CreateFolderFile(isDir, folderPath, folderFileName, fileContent)
          .then((newFile: FolderFile) => {
            showSnackbar({
              severity: "info",
              summary: `Created ${isDir ? "Folder" : "File"}`,
              detail: `Created ${isDir ? "Folder" : "File"} ${newFile.name}`,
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
      aria-labelledby="modify-folder-dialog-title"
    >
      <DialogTitle id="modify-folder-file-dialog-title">
        <Grid container>
          <Grid size="grow">
            <span>
              {isEdit ? "Edit" : "Create"} {isDir ? "Folder" : "File"}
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
        <Grid container>
          <Grid size="grow">
            <Breadcrumbs sx={{ pb: 1, width: "fit-content" }}>
              {GetBreadcrumbs(folderPath).map((segment) => (
                <Typography component="h4" sx={{ fontWeight: "bold" }}>
                  {segment.name}
                </Typography>
              ))}
            </Breadcrumbs>
          </Grid>
          <Grid>
            {hasChanged && (
              <Typography>
                <FontAwesomeIcon icon={faExclamationCircle} /> Change Detected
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
          {!isDir && (
            <>
              <FormLabel sx={{ fontWeight: "bold" }} htmlFor="fileContent">
                File Contents
              </FormLabel>
              <Box sx={{ border: "1px solid grey" }}>
                <Editor
                  height="250px"
                  language={language}
                  value={fileContent}
                  onChange={handleEditorOnChange}
                  onMount={handleEditorDidMount}
                />
              </Box>
            </>
          )}
        </Box>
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
          >
            Submit
          </AccessButton>
        </>
      </DialogActions>
    </Dialog>
  );
}

export default PluginFileManagerFolderFile;
