import { faPython } from "@fortawesome/free-brands-svg-icons";
import {
  faClone,
  faFileLines,
  faFolder,
  faPencil,
  faPlus,
  faTrashCan,
  faXmark,
} from "@fortawesome/free-solid-svg-icons";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  Box,
  Breadcrumbs,
  ButtonGroup,
  Dialog,
  DialogContent,
  DialogTitle,
  Grid,
  Link,
  Stack,
} from "@mui/material";
import { useCallback, useEffect, useRef, useState } from "react";

import { Config, FolderData, FolderFile } from "../models/models";
import { useConfirmDialog } from "../providers/ConfirmDialogProvider";
import { useSnackbar } from "../providers/SnackbarProvider";
import {
  CopyFolderFile,
  DeleteFolderFile,
  GetFolder,
} from "../services/folder_service";
import { checkPermission } from "../services/permission_service";
import { FAIcon, GetBreadcrumbs } from "../services/util_service";
import AccessButton from "./AccessButton";
import EnhancedTable from "./EnhancedTable/components/EnhancedTable";
import PluginFileManagerFolderFile from "./PluginFileManagerFolderFile";

function PluginFileManager({
  config,
  folderPath,
  pluginFolder,
  isVisible = false,
  onClose,
}: {
  config: Config;
  folderPath?: string;
  pluginFolder?: string;
  isVisible: boolean;
  onClose: () => void;
}) {
  const showSnackbar = useSnackbar();
  const showConfirmDialog = useConfirmDialog();
  const isDir = useRef<boolean>(false);
  const isEdit = useRef<boolean>(false);
  const selectedFolderFile = useRef<string>("");
  const [folder, setFolder] = useState<string>("");
  const [files, setFiles] = useState<Array<FolderFile>>([]);
  const [loading, setLoading] = useState(false);

  const [folderFileDialogVisible, setFolderFileDialogVisible] =
    useState<boolean>(false);

  const path = useRef<string | undefined>(folderPath);

  const loadFolder = useCallback(() => {
    setLoading(true);
    GetFolder(path.current, pluginFolder)
      .then((folderData: FolderData) => {
        setFolder(folderData.dir);
        const sortedFiles = folderData.files.sort((a, b) => {
          // Sort by isDir first (directories before files)
          if (a.isDir !== b.isDir) {
            return a.isDir ? -1 : 1;
          }
          // Sort alphabetically by name second
          return a.name.localeCompare(b.name);
        });
        setFiles(sortedFiles);
        setLoading(false);
      })
      .catch((error) => {
        setLoading(false);
        showSnackbar({
          severity: "error",
          summary: "Error",
          detail: `Error fetching folders: ${error}`,
          life: 3000,
        });
      });
  }, [folder, files]);

  useEffect(() => {
    if (isVisible) {
      loadFolder();
    }
  }, [isVisible]);

  function handleCreateFile() {
    isDir.current = false;
    isEdit.current = false;
    setFolderFileDialogVisible(true);
  }

  function handleCreateFolder() {
    isDir.current = true;
    isEdit.current = false;
    setFolderFileDialogVisible(true);
  }

  function handleEditFolderFile(folderFile: FolderFile) {
    isEdit.current = true;
    isDir.current = folderFile.isDir;
    selectedFolderFile.current = folderFile.path;
    setFolderFileDialogVisible(true);
  }

  function handleDuplicateFolderFile(folderFile: FolderFile) {
    CopyFolderFile(folderFile.path)
      .then((newFile) => {
        showSnackbar({
          severity: "info",
          summary: `Copied ${folderFile.isDir ? "Folder" : "File"}`,
          detail: `Copied ${folderFile.name} to ${newFile.name}`,
          life: 3000,
        });
        loadFolder();
      })
      .catch((error: any) => {
        showSnackbar({
          severity: "error",
          summary: "Error",
          detail: `Error copying ${folderFile.isDir ? "Folder" : "File"}: ${error}`,
          life: 3000,
        });
      });
  }

  function handleDeleteFolderFile(folderFile: FolderFile) {
    showConfirmDialog({
      accept: () => {
        if (folderFile) {
          DeleteFolderFile(folderFile.path)
            .then(() => {
              setFiles((currentFiles) => {
                return currentFiles.filter((f) => f.name !== folderFile.name);
              });
              showSnackbar({
                severity: "info",
                summary: `${folderFile.isDir ? "Folder" : "File"}  Deleted`,
                detail: `Deleted: ${folderFile.name}`,
                life: 3000,
              });
            })
            .catch((error: any) => {
              showSnackbar({
                severity: "error",
                summary: "Error",
                detail: `Error deleting ${folderFile.isDir ? "Folder" : "File"}: ${error}`,
                life: 3000,
              });
            });
        }
      },
      message: `Are you sure you want to delete ${folderFile.isDir ? "folder" : "file"} '${folderFile.name}'?`,
      header: "Confirmation",
    });
  }

  function fileNameTemplate(rowData: FolderFile) {
    if (rowData.isDir) {
      return (
        <span>
          <FAIcon
            icon={faFolder}
            title="Directory"
            role="img"
            aria-label="Directory"
            sx={{ mr: 1 }}
          />
          <Link
            component="button"
            onClick={() => {
              path.current = rowData.path;
              loadFolder();
            }}
          >
            {rowData.name}
          </Link>
        </span>
      );
    }
    return (
      <span>
        <FAIcon
          icon={
            rowData.name.toLowerCase().endsWith(".py") ? faPython : faFileLines
          }
          title="File"
          role="img"
          aria-label="File"
          sx={{ mr: 1 }}
        />
        {rowData.name}
      </span>
    );
  }

  function actionButtonTemplate(folderFile: FolderFile) {
    if (!checkPermission(config, "GARDEN_ADMIN", { global: true })) {
      return <></>;
    }
    return (
      <Box sx={{ display: "flex" }}>
        <ButtonGroup>
          <AccessButton
            data-testid={`edit-btn-${folderFile.name}`}
            aria-label={`Edit ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            tooltip={`Edit ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            onClick={() => handleEditFolderFile(folderFile)}
          >
            <FontAwesomeIcon icon={faPencil} />
          </AccessButton>
          <AccessButton
            data-testid={`duplicate-btn-${folderFile.name}`}
            aria-label={`Duplicate ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            tooltip={`Duplicate ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            onClick={() => handleDuplicateFolderFile(folderFile)}
          >
            <FontAwesomeIcon icon={faClone} />
          </AccessButton>
          <AccessButton
            data-testid={`delete-btn-${folderFile.name}`}
            aria-label={`Delete ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            tooltip={`Delete ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            onClick={() => handleDeleteFolderFile(folderFile)}
            color="warning"
          >
            <FontAwesomeIcon icon={faTrashCan} />
          </AccessButton>
        </ButtonGroup>
      </Box>
    );
  }

  // return (

  // }

  return (
    <>
      <Dialog
        data-testid="folder-dialog"
        open={isVisible}
        onClose={onClose}
        fullWidth={true}
        maxWidth="md"
        aria-labelledby="folder-dialog-title"
      >
        <DialogTitle id="folder-dialog-title">
          <Grid container>
            <Grid size="grow">
              <span>Plugin File Manager</span>
            </Grid>
            <Grid>
              <AccessButton
                sx={{ mr: 2 }}
                onClick={onClose}
                aria-label="Close folder dialog"
              >
                <FontAwesomeIcon icon={faXmark} />
              </AccessButton>
            </Grid>
          </Grid>
        </DialogTitle>
        <DialogContent dividers>
          <Stack direction="row">
            <Breadcrumbs sx={{ pb: 1, width: "fit-content" }}>
              {GetBreadcrumbs(folder).map((segment) => (
                <Link
                  component="button"
                  onClick={() => {
                    path.current = segment.fullPath;
                    loadFolder();
                  }}
                >
                  {segment.name}
                </Link>
              ))}
            </Breadcrumbs>
            <Box sx={{ ml: "auto" }}>
              <AccessButton
                onClick={() => handleCreateFile()}
                aria-label="Create File"
                sx={{ mr: 1 }}
              >
                <FAIcon icon={faPlus} sx={{ mr: 1 }} /> File
              </AccessButton>
              <AccessButton
                onClick={() => handleCreateFolder()}
                aria-label="Create Folder"
              >
                <FAIcon icon={faPlus} sx={{ mr: 1 }} /> Folder
              </AccessButton>
            </Box>
          </Stack>
          <div>
            <EnhancedTable
              data-testid="plugin-file-manager-datatable"
              data={files}
              isLoading={loading}
              aria-label="Plugin File Manager Table"
              defaultRowsPerPageOptions={10}
              columns={[
                {
                  id: "name",
                  field: "name",
                  label: "Name",
                  sortable: true,
                  filterable: true,
                  isString: true,
                  template: fileNameTemplate,
                },
                {
                  id: "size",
                  field: "size",
                  label: "Size",
                  sortable: true,
                  filterable: true,
                  isString: true,
                },
                {
                  id: "modified_timestamp",
                  field: "modified_timestamp",
                  label: "Modified",
                  sortable: true,
                  filterable: true,
                  isString: true,
                  template: (row) => (
                    <span>
                      {new Date(row.modified_timestamp).toLocaleString()}
                    </span>
                  ),
                },
                {
                  id: "action",
                  label: "",
                  template: actionButtonTemplate,
                },
              ]}
            />
          </div>
        </DialogContent>
      </Dialog>

      {folderFileDialogVisible && (
        <PluginFileManagerFolderFile
          isEdit={isEdit.current}
          isDir={isDir.current}
          folderPath={
            selectedFolderFile.current ? selectedFolderFile.current : folder
          }
          isVisible={folderFileDialogVisible}
          onClose={() => {
            setFolderFileDialogVisible(false);
            selectedFolderFile.current = "";
          }}
          onUpdate={() => loadFolder()}
        />
      )}
    </>
  );
}

export default PluginFileManager;
