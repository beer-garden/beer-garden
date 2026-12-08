import {
  faClone,
  faFile,
  faFolder,
  faFolderOpen,
  faTrashCan,
} from "@fortawesome/free-solid-svg-icons";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { Alert, Box, ButtonGroup, Typography } from "@mui/material";
import { RefObject, useCallback, useEffect, useRef, useState } from "react";

import AccessButton from "../components/AccessButton";
import EnhancedTable from "../components/EnhancedTable/components/EnhancedTable";
import FolderTreeMenu from "../components/FolderTreeMenu";
import { Config, FolderFile, TourStepProps } from "../models/models";
import { useConfirmDialog } from "../providers/ConfirmDialogProvider";
import { useSnackbar } from "../providers/SnackbarProvider";
import { DeleteFolder, GetFolders } from "../services/folder_service";
import { checkPermission } from "../services/permission_service";
import {
  AddTourStep,
  ClearTourSteps,
  GenerateTourProps,
} from "../services/tour_service";
import { FAIcon } from "../services/util_service";

function PluginDirectoryIndex({
  config,
  tourStepsRef,
}: {
  config: Config;
  tourStepsRef: RefObject<Array<TourStepProps>>;
}) {
  const showSnackbar = useSnackbar();
  const showConfirmDialog = useConfirmDialog();
  const [folders, setFolders] = useState<Array<FolderFile>>([]);
  const [loading, setLoading] = useState(false);

  const folderMetadata = useRef<FolderFile | undefined>(undefined);

  const [folderDialogVisible, setFolderDialogVisible] = useState(false);

  const tourUuid = "plugin_directory_index_tour";
  const tourPrefix = "plugin_directory_index";

  const folderTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: "Folder",
    content: "This is a folder",
    layer: "COMPONENT",
    pos: 1,
  };

  const fileTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: "File",
    content: "This is a file",
    layer: "COMPONENT",
    pos: 2,
  };

  const deleteFolderTourStep: TourStepProps = {
    prefix: tourPrefix,
    uuid: tourUuid,
    label: "Delete Folder",
    content:
      "Click here to delete an existing plugin folder. This will recursively delete the folder and its contents.",
    layer: "COMPONENT",
    pos: 3,
  };

  const loadFolders = useCallback(() => {
    setLoading(true);

    GetFolders()
      .then((folders: Array<FolderFile>) => {
        setFolders(folders);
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
  }, [folders]);

  useEffect(() => {
    loadFolders();
  }, []);

  useEffect(() => {
    ClearTourSteps(tourStepsRef, tourUuid);

    if (folders && folders.length > 0) {
      AddTourStep(tourStepsRef, folderTourStep);
      AddTourStep(tourStepsRef, deleteFolderTourStep);
    }

    return () => {
      ClearTourSteps(tourStepsRef, tourUuid);
    };
  }, [folders]);

  function handleOpenFolder(folderFile: FolderFile) {
    folderMetadata.current = folderFile;
    setFolderDialogVisible(true);
  }

  const header = (
    <div>
      <Box
        sx={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 1,
        }}
      >
        <Typography variant="h2" component="h1">
          Plugin Folder Management
        </Typography>

        <Box sx={{ display: "flex" }}></Box>
      </Box>
      <div>
        {config?.auth_enabled == false && (
          <Alert sx={{ mx: 1, mb: 1 }} severity="error">
            Warning - Beergarden authorization is currently disabled. Changes
            made here will be persisted, but permissions will not be enforced.
            Contact your administator to enable this feature.
          </Alert>
        )}
      </div>
    </div>
  );

  function PluginFoldersTable() {
    function handleDeleteFolder(folderFile: FolderFile) {
      showConfirmDialog({
        accept: () => {
          if (folderFile && folderFile.isDir) {
            DeleteFolder(folderFile.path)
              .then(() => {
                setFolders((currentFolders) => {
                  return currentFolders.filter(
                    (f) => f.name !== folderFile.name,
                  );
                });
                showSnackbar({
                  severity: "info",
                  summary: "Folder Deleted",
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
        message: `Are you sure you want to delete folder '${folderFile.name}'?`,
        header: "Confirmation",
      });
    }

    function fileNameTemplate(rowData: FolderFile) {
      if (rowData.isDir) {
        return (
          <span {...GenerateTourProps(folderTourStep)}>
            <FAIcon
              icon={faFolder}
              title="Directory"
              role="img"
              aria-label="Directory"
              sx={{ mr: 1 }}
            />
            {rowData.name}
          </span>
        );
      }
      return (
        <span {...GenerateTourProps(fileTourStep)}>
          <FAIcon
            icon={faFile}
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
            {folderFile.isDir && (
              <>
                <AccessButton
                  data-testid={`open-btn-${folderFile.name}`}
                  aria-label={`Open Folder ${folderFile.name}`}
                  tooltip={`Open Folder ${folderFile.name}`}
                  onClick={() => handleOpenFolder(folderFile)}
                  {...GenerateTourProps(deleteFolderTourStep)}
                >
                  <FontAwesomeIcon icon={faFolderOpen} />
                </AccessButton>
                <AccessButton
                  data-testid={`duplicate-btn-${folderFile.name}`}
                  aria-label={`Duplicate Folder ${folderFile.name}`}
                  tooltip={`Duplicate Folder ${folderFile.name}`}
                  onClick={() => handleDeleteFolder(folderFile)}
                  {...GenerateTourProps(deleteFolderTourStep)}
                >
                  <FontAwesomeIcon icon={faClone} />
                </AccessButton>
                <AccessButton
                  data-testid={`delete-btn-${folderFile.name}`}
                  aria-label={`Delete Folder ${folderFile.name}`}
                  tooltip={`Delete Folder ${folderFile.name}`}
                  onClick={() => handleDeleteFolder(folderFile)}
                  {...GenerateTourProps(deleteFolderTourStep)}
                >
                  <FontAwesomeIcon icon={faTrashCan} />
                </AccessButton>
              </>
            )}
          </ButtonGroup>
        </Box>
      );
    }

    return (
      <div>
        <EnhancedTable
          data-testid="folders-datatable"
          data={folders}
          isLoading={loading}
          aria-label="Plugin Folders Table"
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
          header={header}
          defaultOrderBy="name"
          defaultOrder="desc"
        />
      </div>
    );
  }

  return (
    <div>
      {folderDialogVisible && (
        <FolderTreeMenu
          dialogVisible={folderDialogVisible}
          folderMetadata={folderMetadata.current}
          onClose={() => {
            setFolderDialogVisible(false);
          }}
        />
      )}
      <PluginFoldersTable />
    </div>
  );
}

export default PluginDirectoryIndex;
