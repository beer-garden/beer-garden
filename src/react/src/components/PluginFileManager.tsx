import { faPython } from "@fortawesome/free-brands-svg-icons";
import {
  faClone,
  faFileLines,
  faFolder,
  faPencil,
  faPlus,
  faRunning,
  faTrashCan,
  faUpload,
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
  Tooltip,
} from "@mui/material";
import { useCallback, useEffect, useRef, useState } from "react";

import { Runner, System } from "../models/brewtils-types";
import { Config, FolderData, FolderFile } from "../models/models";
import { useConfirmDialog } from "../providers/ConfirmDialogProvider";
import { useSnackbar } from "../providers/SnackbarProvider";
import {
  DeleteFolderFile,
  GetFolder,
  UploadFile,
} from "../services/folder_service";
import { checkPermission } from "../services/permission_service";
import { GetRunnerList } from "../services/runner_service";
import { GetSystemList } from "../services/system_service";
import {
  CreateUniqueFileFolderName,
  FAIcon,
  GetBreadcrumbs,
} from "../services/util_service";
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
  const isRunning = useRef<boolean>(false);
  const associatedSystem = useRef<System | undefined>(undefined);
  const selectedFolderFile = useRef<string>("");
  const newFolderFileName = useRef<string | undefined>(undefined);
  const [folder, setFolder] = useState<string>("");
  const [files, setFiles] = useState<Array<FolderFile>>([]);
  const [loading, setLoading] = useState(false);

  const [folderFileDialogVisible, setFolderFileDialogVisible] =
    useState<boolean>(false);

  const path = useRef<string | undefined>(folderPath);

  const associatedRunnerRef = useRef<Runner[] | undefined>(undefined);
  const systemsRef = useRef<System[] | undefined>(undefined);

  const RunnersByName = (name: string) => {
    return associatedRunnerRef.current?.filter((runner) => runner.name == name);
  };

  const RunnersIncludeName = (name: string) => {
    const runners = RunnersByName(name);
    if (runners && runners.length > 0) {
      return true;
    }
    return false;
  };

  const RunnerStatusCountsName = (name: string) => {
    const runners = RunnersByName(name);
    if (runners) {
      const counts = runners.reduce(
        (acc, item) => {
          if (item.stopped) {
            acc.stopped += 1;
          } else if (item.dead) {
            acc.dead += 1;
          } else {
            if (item.instance_id) {
              acc.running += 1;
            } else {
              acc.warning += 1;
            }
          }
          return acc;
        },
        { running: 0, stopped: 0, warning: 0, dead: 0 },
      );

      return counts;
    }
    return { running: 0, stopped: 0, warning: 0, dead: 0 };
  };

  const getAssociatedSystem = (name: string) => {
    const runners = RunnersByName(name);
    if (runners) {
      const matchingSystems = systemsRef.current?.filter((system) =>
        runners.some((runner) =>
          system.instances?.some(
            (systemInstance) => systemInstance.id == runner.instance_id,
          ),
        ),
      );
      if (matchingSystems && matchingSystems.length == 1) {
        const matchingSystem = matchingSystems[0];
        return matchingSystem;
      }
    }
  };

  const getRunningSystem = (path: string) => {
    const breadcrumbs = GetBreadcrumbs(path);
    if (breadcrumbs.length > 1) {
      const name = breadcrumbs[1].name;
      return getAssociatedSystem(name);
    }
  };

  const getIsRunning = (path: string) => {
    const breadcrumbs = GetBreadcrumbs(path);
    if (breadcrumbs.length > 1) {
      const counts = RunnerStatusCountsName(breadcrumbs[1].name);
      if (counts.running > 0 || counts.stopped > 0 || counts.warning > 0) {
        return true;
      }
    }

    return false;
  };

  const DisplayStatusCountsName = (name: string) => {
    const counts = RunnerStatusCountsName(name);
    const system = getAssociatedSystem(name);

    return (
      <>
        {(counts.running > 0 || counts.stopped > 0 || counts.warning > 0) && (
          <Tooltip
            title={`Running Plugin ${system?.namespace} / ${system?.name} (${system?.version})`}
          >
            <FAIcon icon={faRunning} sx={{ ml: 1 }} />
          </Tooltip>
        )}
      </>
    );
  };

  const loadSystems = () => {
    GetSystemList()
      .then((systems) => {
        systemsRef.current = systems;
      })
      .catch((error) => {
        console.error("Error loading systems", error);
        showSnackbar({
          severity: "error",
          summary: "Error",
          detail: `Error loading systems: ${error}`,
          life: 3000,
        });
      });
  };

  const loadRunners = () => {
    if (associatedRunnerRef.current === undefined) {
      GetRunnerList()
        .then((runners) => {
          associatedRunnerRef.current = runners;
          loadSystems();
        })
        .catch((error) => {
          console.error("Error loading runners", error);
          showSnackbar({
            severity: "error",
            summary: "Error",
            detail: `Error loading runners: ${error}`,
            life: 3000,
          });
        });
    }
  };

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
        if (folderData.files) {
          loadRunners();
        }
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

  function handleFileUpload(event: any) {
    const file = event?.target?.files?.[0];

    if (!file) {
      showSnackbar({
        severity: "error",
        summary: "Error",
        detail: "No file selected for upload",
        life: 3000,
      });
      return;
    }

    UploadFile(folder, file)
      .then((newFile) => {
        showSnackbar({
          severity: "info",
          summary: `Uploaded file`,
          detail: `Uploaded ${newFile.name}`,
          life: 3000,
        });
        loadFolder();
      })
      .catch((error: any) => {
        showSnackbar({
          severity: "error",
          summary: "Error",
          detail: `Error uploading ${file.name}: ${error}`,
          life: 3000,
        });
      });
  }

  function handleCreateFile() {
    isDir.current = false;
    isEdit.current = false;
    isRunning.current = false;
    setFolderFileDialogVisible(true);
  }

  function handleCreateFolder() {
    isDir.current = true;
    isEdit.current = false;
    isRunning.current = false;
    setFolderFileDialogVisible(true);
  }

  function handleEditFolderFile(folderFile: FolderFile) {
    isEdit.current = true;
    isDir.current = folderFile.isDir;
    selectedFolderFile.current = folderFile.path;
    isRunning.current = getIsRunning(folderFile.path);
    associatedSystem.current = getRunningSystem(folderFile.path);
    setFolderFileDialogVisible(true);
  }

  function handleDuplicateFolderFile(folderFile: FolderFile) {
    isEdit.current = false;
    isDir.current = folderFile.isDir;

    const dest = CreateUniqueFileFolderName(
      files.map((file) => file.name),
      folderFile.name,
    );

    selectedFolderFile.current = folderFile.path;
    newFolderFileName.current = dest;
    setFolderFileDialogVisible(true);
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
          {RunnersIncludeName(rowData.name) &&
            GetBreadcrumbs(folder).length == 1 &&
            DisplayStatusCountsName(rowData.name)}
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
            permission="GARDEN_ADMIN"
          >
            <FontAwesomeIcon icon={faPencil} />
          </AccessButton>
          <AccessButton
            data-testid={`duplicate-btn-${folderFile.name}`}
            aria-label={`Duplicate ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            tooltip={`Duplicate ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            onClick={() => handleDuplicateFolderFile(folderFile)}
            permission="GARDEN_ADMIN"
          >
            <FontAwesomeIcon icon={faClone} />
          </AccessButton>
          <AccessButton
            data-testid={`delete-btn-${folderFile.name}`}
            aria-label={`Delete ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            tooltip={`Delete ${folderFile.isDir ? "Folder" : "File"} ${folderFile.name}`}
            onClick={() => handleDeleteFolderFile(folderFile)}
            color="warning"
            permission="GARDEN_ADMIN"
          >
            <FontAwesomeIcon icon={faTrashCan} />
          </AccessButton>
        </ButtonGroup>
      </Box>
    );
  }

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
            <>
              {GetBreadcrumbs(folder).map((segment, index) => (
                <span key={`${segment.name}-${index}`}>
                  {index == 1 && DisplayStatusCountsName(segment.name)}
                </span>
              ))}
            </>
            <Box sx={{ ml: "auto" }}>
              <AccessButton
                onClick={() => handleCreateFile()}
                aria-label="Create File"
                sx={{ mr: 1 }}
                permission="GARDEN_ADMIN"
              >
                <FAIcon icon={faPlus} sx={{ mr: 1 }} /> File
              </AccessButton>
              <AccessButton
                onClick={() => handleCreateFolder()}
                aria-label="Create Folder"
                sx={{ mr: 1 }}
                permission="GARDEN_ADMIN"
              >
                <FAIcon icon={faPlus} sx={{ mr: 1 }} /> Folder
              </AccessButton>
              <AccessButton
                component="label"
                aria-label="Upload File"
                role={undefined}
                tabIndex={-1}
                permission="GARDEN_ADMIN"
              >
                <FAIcon icon={faUpload} sx={{ mr: 1 }} /> Upload
                <input type="file" hidden onChange={handleFileUpload} />
              </AccessButton>
            </Box>
          </Stack>
          <div>
            <EnhancedTable
              data-testid="plugin-file-manager-datatable"
              data={files}
              keyField="name"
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
                  isNumeric: true,
                },
                {
                  id: "modified_timestamp",
                  field: "modified_timestamp",
                  label: "Modified",
                  sortable: true,
                  filterable: true,
                  isDate: true,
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
          isRunning={isRunning.current}
          associatedSystem={associatedSystem.current}
          isEdit={isEdit.current}
          isDir={isDir.current}
          folderPath={
            selectedFolderFile.current ? selectedFolderFile.current : folder
          }
          newFolderFileName={newFolderFileName.current}
          isVisible={folderFileDialogVisible}
          onClose={() => {
            setFolderFileDialogVisible(false);
            selectedFolderFile.current = "";
            newFolderFileName.current = undefined;
          }}
          onUpdate={() => loadFolder()}
        />
      )}
    </>
  );
}

export default PluginFileManager;
