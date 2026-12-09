import {
  faClone,
  faFileLines,
  faFolder,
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
} from "@mui/material";
import { useCallback, useEffect, useRef, useState } from "react";

import { Config, FolderData, FolderFile } from "../models/models";
import { useConfirmDialog } from "../providers/ConfirmDialogProvider";
import { useSnackbar } from "../providers/SnackbarProvider";
import { DeleteFolderFile, GetFolder } from "../services/folder_service";
import { checkPermission } from "../services/permission_service";
import { FAIcon } from "../services/util_service";
import AccessButton from "./AccessButton";
import EnhancedTable from "./EnhancedTable/components/EnhancedTable";

function PluginFileManager({
  config,
  folderPath,
  isVisible = false,
  onClose,
}: {
  config: Config;
  folderPath?: string;
  isVisible: boolean;
  onClose: () => void;
}) {
  const showSnackbar = useSnackbar();
  const showConfirmDialog = useConfirmDialog();
  const [folder, setFolder] = useState<string>("");
  const [files, setFiles] = useState<Array<FolderFile>>([]);
  const [loading, setLoading] = useState(false);

  const path = useRef<string | undefined>(folderPath);

  const getBreadcrumbs = (dir: string) => {
    const segments = dir.split("/");

    return segments.map((name, index) => {
      const fullPath = segments.slice(0, index + 1).join("/");

      return {
        name,
        fullPath,
      };
    });
  };

  const loadFolder = useCallback(() => {
    setLoading(true);
    GetFolder(path.current)
      .then((folderData: FolderData) => {
        setFolder(folderData.dir);
        setFiles(folderData.files);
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

  function PluginFileManagerTable() {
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
                  detail: `Error deleting the folder: ${error}`,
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
            icon={faFileLines}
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
            <>
              <AccessButton
                data-testid={`duplicate-btn-${folderFile.name}`}
                aria-label={`Duplicate ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
                tooltip={`Duplicate ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
                onClick={() => handleDeleteFolderFile(folderFile)}
              >
                <FontAwesomeIcon icon={faClone} />
              </AccessButton>
              <AccessButton
                data-testid={`delete-btn-${folderFile.name}`}
                aria-label={`Delete ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
                tooltip={`Delete ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
                onClick={() => handleDeleteFolderFile(folderFile)}
              >
                <FontAwesomeIcon icon={faTrashCan} />
              </AccessButton>
            </>
          </ButtonGroup>
        </Box>
      );
    }

    return (
      <div>
        <EnhancedTable
          data-testid="plugin-file-manager-datatable"
          data={files}
          isLoading={loading}
          aria-label="Plugin File Manager Table"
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
                <span>{new Date(row.modified_timestamp).toLocaleString()}</span>
              ),
            },
            {
              id: "action",
              label: "",
              template: actionButtonTemplate,
            },
          ]}
          defaultOrderBy="name"
          defaultOrder="desc"
        />
      </div>
    );
  }

  return (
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
        <Breadcrumbs sx={{ pb: 1, width: "fit-content" }}>
          {getBreadcrumbs(folder).map((segment) => (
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
        <PluginFileManagerTable />
      </DialogContent>
    </Dialog>
  );
}

export default PluginFileManager;
