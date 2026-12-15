import { faXmark } from "@fortawesome/free-solid-svg-icons";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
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
import { ChangeEvent, useEffect, useState } from "react";

import { FolderFile } from "../models/models";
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
  const [folderFileName, setFolderFileName] = useState<string>("");
  const [fileContent, setFileContent] = useState<string>("");

  const loadFolderFile = () => {
    if (isEdit) {
      GetFolderFile(folderPath)
        .then((folderFile: FolderFile) => {
          setFolderFileName(folderFile.name);
          if (folderFile.content) {
            setFileContent(folderFile.content);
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

  function handleSubmit() {
    if (isEdit) {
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
        <Breadcrumbs sx={{ pb: 1, width: "fit-content" }}>
          {GetBreadcrumbs(folderPath).map((segment) => (
            <Typography component="h4" sx={{ fontWeight: "bold" }}>
              {segment.name}
            </Typography>
          ))}
        </Breadcrumbs>
        {/* {alert && (
          <Alert
            sx={{ mb: 1 }}
            severity={alert.severity}
            onClose={handleDismissAlert}
          >
            {alert.detail}
          </Alert>
        )} */}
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
            // disabled={disabled}
            onChange={(e: ChangeEvent<HTMLInputElement>) =>
              setFolderFileName(e.target.value)
            }
          />
          {!isDir && (
            <>
              <FormLabel sx={{ fontWeight: "bold" }} htmlFor="fileContent">
                File Contents
              </FormLabel>
              <TextField
                multiline
                fullWidth
                minRows={10}
                id="fileContent"
                type="text"
                sx={{ mb: 1 }}
                value={fileContent}
                // disabled={disabled}
                onChange={(e: ChangeEvent<HTMLInputElement>) =>
                  setFileContent(e.target.value)
                }
                slotProps={{
                  htmlInput: {
                    style: {
                      whitespace: "pre",
                      overflowX: "auto",
                      tabSize: 4,
                    },
                  },
                }}
              />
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
