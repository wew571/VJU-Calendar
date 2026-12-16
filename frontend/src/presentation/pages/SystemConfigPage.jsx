import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Plus, RotateCcw, Save, Trash2 } from "lucide-react";
import { FormRow } from "@/components/shared/form-row";
import { Notice } from "@/components/shared/notice";
import { Panel } from "@/components/shared/panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { useAppData } from "@/context/AppDataContext";
import { useEventLog } from "@/context/EventLogContext";
import { getSystemConfig, resetSystemConfig, updateSystemConfig } from "@/services/api";

function cloneConfig(cfg) {
  return JSON.parse(JSON.stringify(cfg));
}

function toInt(value, fallback = 0) {
  const n = Number.parseInt(String(value), 10);
  return Number.isNaN(n) ? fallback : n;
}

export default function SystemConfigPage() {
  const appData = useAppData();
  const { log } = useEventLog();
  const [config, setConfig] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [newCampusName, setNewCampusName] = useState("");

  const loadConfig = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await getSystemConfig();
      setConfig(cloneConfig(res.config));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadConfig();
  }, [loadConfig]);

  const patch = (updater) => {
    setConfig((prev) => {
      if (!prev) return prev;
      const next = cloneConfig(prev);
      updater(next);
      return next;
    });
    setNotice("");
  };

  const handleNumDaysChange = (raw) => {
    const numDays = Math.max(1, toInt(raw, 1));
    patch((draft) => {
      draft.calendar.numDays = numDays;
      while (draft.calendar.dayLabels.length < numDays) {
        const idx = draft.calendar.dayLabels.length;
        draft.calendar.dayLabels.push(`Ngày ${idx + 1}`);
      }
      while (draft.calendar.slotDayNames.length < numDays) {
        const idx = draft.calendar.slotDayNames.length;
        draft.calendar.slotDayNames.push(`Ngay ${idx + 1}`);
      }
      draft.calendar.dayLabels = draft.calendar.dayLabels.slice(0, numDays);
      draft.calendar.slotDayNames = draft.calendar.slotDayNames.slice(0, numDays);
    });
  };

  const handleSave = async () => {
    if (!config) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const res = await updateSystemConfig(config);
      setConfig(cloneConfig(res.config));
      setNotice("Đã lưu và áp dụng cấu hình tham số động vào hệ thống và cơ sở dữ liệu.");
      log?.("Đã cập nhật cấu hình tham số hệ thống.", "success");
      if (appData?.data) {
        appData.refreshData?.().catch(() => {});
      }
    } catch (err) {
      setError(err.message);
      log?.(`Lưu cấu hình thất bại: ${err.message}`, "error");
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    if (!window.confirm("Khôi phục toàn bộ tham số về cấu hình mặc định ban đầu?")) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const res = await resetSystemConfig();
      setConfig(cloneConfig(res.config));
      setNotice("Đã khôi phục cấu hình mặc định.");
      log?.("Đã khôi phục cấu hình tham số mặc định.", "success");
      if (appData?.data) {
        appData.refreshData?.().catch(() => {});
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const addCampus = () => {
    const key = newCampusName.trim().toLowerCase();
    if (!key) return;
    patch((draft) => {
      if (!draft.campuses.sessionBlocks[key]) {
        draft.campuses.sessionBlocks[key] = [[1, Math.min(5, draft.calendar.slotsPerDay)]];
      }
      if (!draft.campuses.priority.includes(key)) {
        draft.campuses.priority.push(key);
      }
    });
    setNewCampusName("");
  };

  if (loading) {
    return (
      <div className="text-muted-foreground py-8 text-center text-sm">
        Đang tải bảng cấu hình tham số...
      </div>
    );
  }

  if (!config) {
    return (
      <Notice tone="red" icon={AlertTriangle}>
        {error || "Không tải được cấu hình hệ thống."}
      </Notice>
    );
  }

  const ag = config.availabilityGenerator;
  const weightSum = Object.values(ag.selectionGroupWeights || {}).reduce(
    (sum, v) => sum + Number(v || 0),
    0,
  );
  const groupKeys = Object.keys(ag.selectionGroupWeights || {});

  return (
    <div className="mx-auto max-w-5xl space-y-4 pb-8">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-muted-foreground text-sm">
          Thay đổi tham số có hiệu lực ngay lập tức và được lưu bền vững vào cơ sở dữ liệu.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" size="sm" onClick={loadConfig} disabled={saving}>
            Tải lại
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={handleReset} disabled={saving}>
            <RotateCcw className="size-4" />
            Khôi phục mặc định
          </Button>
          <Button type="button" size="sm" onClick={handleSave} disabled={saving}>
            <Save className="size-4" />
            {saving ? "Đang lưu..." : "Lưu cấu hình"}
          </Button>
        </div>
      </div>

      {error && (
        <Notice tone="red" icon={AlertTriangle}>
          {error}
        </Notice>
      )}
      {notice && (
        <Notice tone="emerald" icon={CheckCircle2}>
          {notice}
        </Notice>
      )}

      {/* 1. Lịch tuần */}
      <Panel
        title="1. Lịch tuần (calendar)"
        description="Số ngày trong tuần, số tiết mỗi ngày, thời lượng mặc định và nhãn hiển thị từng ngày."
      >
        <div className="grid gap-3 md:grid-cols-2">
          <FormRow label="Số ngày / tuần">
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                max={7}
                value={config.calendar.numDays}
                onChange={(e) => handleNumDaysChange(e.target.value)}
              />
            )}
          </FormRow>
          <FormRow label="Số tiết / ngày">
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                max={20}
                value={config.calendar.slotsPerDay}
                onChange={(e) =>
                  patch((d) => {
                    d.calendar.slotsPerDay = toInt(e.target.value, 1);
                  })
                }
              />
            )}
          </FormRow>
          <FormRow label="Số tiết mặc định / buổi">
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                value={config.calendar.defaultDuration}
                onChange={(e) =>
                  patch((d) => {
                    d.calendar.defaultDuration = toInt(e.target.value, 1);
                  })
                }
              />
            )}
          </FormRow>
          <FormRow label="Tiết tối đa khi nhập Excel" hint="Phải >= Số tiết / ngày">
            {(id) => (
              <Input
                id={id}
                type="number"
                min={config.calendar.slotsPerDay}
                value={config.calendar.maxImportedPeriod}
                onChange={(e) =>
                  patch((d) => {
                    d.calendar.maxImportedPeriod = toInt(e.target.value, d.calendar.slotsPerDay);
                  })
                }
              />
            )}
          </FormRow>
        </div>

        <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {config.calendar.dayLabels.map((lbl, idx) => (
            <div key={idx} className="bg-muted/30 space-y-1.5 rounded-lg border p-2.5">
              <p className="text-muted-foreground text-xs font-medium">Ngày index {idx}</p>
              <Input
                aria-label={`Nhãn hiển thị ngày ${idx}`}
                value={lbl}
                onChange={(e) =>
                  patch((d) => {
                    d.calendar.dayLabels[idx] = e.target.value;
                  })
                }
              />
              <Input
                aria-label={`Tên không dấu ngày ${idx}`}
                value={config.calendar.slotDayNames[idx] ?? ""}
                onChange={(e) =>
                  patch((d) => {
                    d.calendar.slotDayNames[idx] = e.target.value;
                  })
                }
              />
            </div>
          ))}
        </div>
      </Panel>

      {/* 2. Số phòng & 3. Giới hạn ngày dạy */}
      <div className="grid gap-4 md:grid-cols-2">
        <Panel
          title="2. Quỹ phòng học (rooms)"
          description="Tổng số suất phòng lý thuyết (LT) và thực hành (LAB) có thể dùng đồng thời."
        >
          <div className="space-y-3">
            <FormRow label="Số phòng lý thuyết (LT)">
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  min={0}
                  value={config.rooms.ltPool}
                  onChange={(e) =>
                    patch((d) => {
                      d.rooms.ltPool = toInt(e.target.value, 0);
                    })
                  }
                />
              )}
            </FormRow>
            <FormRow label="Số phòng thực hành (LAB)">
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  min={0}
                  value={config.rooms.labPool}
                  onChange={(e) =>
                    patch((d) => {
                      d.rooms.labPool = toInt(e.target.value, 0);
                    })
                  }
                />
              )}
            </FormRow>
          </div>
        </Panel>

        <Panel
          title="3. Giới hạn ngày dạy (teacherDayLimits)"
          description="Chỉ số ngày tối đa được xếp (0 = ngày đầu tuần, phải nhỏ hơn Số ngày / tuần)."
        >
          <div className="space-y-3">
            <FormRow
              label="Giảng viên thỉnh giảng (GUEST)"
              hint={`Hiện tối đa đến: ${config.calendar.dayLabels[config.teacherDayLimits.GUEST] ?? "?"}`}
            >
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  min={0}
                  max={Math.max(0, config.calendar.numDays - 1)}
                  value={config.teacherDayLimits.GUEST}
                  onChange={(e) =>
                    patch((d) => {
                      d.teacherDayLimits.GUEST = toInt(e.target.value, 0);
                    })
                  }
                />
              )}
            </FormRow>
            <FormRow
              label="Giảng viên cơ hữu (RESIDENT)"
              hint={`Hiện tối đa đến: ${config.calendar.dayLabels[config.teacherDayLimits.RESIDENT] ?? "?"}`}
            >
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  min={0}
                  max={Math.max(0, config.calendar.numDays - 1)}
                  value={config.teacherDayLimits.RESIDENT}
                  onChange={(e) =>
                    patch((d) => {
                      d.teacherDayLimits.RESIDENT = toInt(e.target.value, 0);
                    })
                  }
                />
              )}
            </FormRow>
          </div>
        </Panel>
      </div>

      {/* 4. Khối ca theo cơ sở */}
      <Panel
        title="4. Khối ca theo cơ sở (campuses)"
        description="Thứ tự ưu tiên cơ sở và danh sách khối ca [tiết đầu, tiết cuối] không được vắt ngang."
      >
        <div className="space-y-4">
          <FormRow
            label="Thứ tự ưu tiên cơ sở"
            hint="Ngăn cách bằng dấu phẩy (vd: hoa lac, my dinh)"
          >
            {(id) => (
              <Input
                id={id}
                value={config.campuses.priority.join(", ")}
                onChange={(e) =>
                  patch((d) => {
                    d.campuses.priority = e.target.value
                      .split(",")
                      .map((s) => s.trim())
                      .filter(Boolean);
                  })
                }
              />
            )}
          </FormRow>

          <div className="grid gap-3 md:grid-cols-2">
            {Object.entries(config.campuses.sessionBlocks).map(([campus, blocks]) => (
              <div key={campus} className="space-y-2 rounded-lg border p-3">
                <div className="flex items-center justify-between gap-2">
                  <Badge variant="secondary">{campus}</Badge>
                  <div className="flex gap-1">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        patch((d) => {
                          d.campuses.sessionBlocks[campus].push([1, Math.min(5, d.calendar.slotsPerDay)]);
                        })
                      }
                    >
                      <Plus className="size-3.5" />
                      Thêm khối
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      aria-label={`Xóa cơ sở ${campus}`}
                      onClick={() =>
                        patch((d) => {
                          delete d.campuses.sessionBlocks[campus];
                          d.campuses.priority = d.campuses.priority.filter((p) => p !== campus);
                        })
                      }
                    >
                      <Trash2 className="size-3.5" />
                    </Button>
                  </div>
                </div>
                {blocks.map(([start, end], bIdx) => (
                  <div key={bIdx} className="flex items-center gap-2">
                    <span className="text-muted-foreground w-14 text-xs">Khối {bIdx + 1}:</span>
                    <Input
                      type="number"
                      min={1}
                      max={config.calendar.slotsPerDay}
                      aria-label={`${campus} khối ${bIdx + 1} tiết đầu`}
                      value={start}
                      onChange={(e) =>
                        patch((d) => {
                          d.campuses.sessionBlocks[campus][bIdx][0] = toInt(e.target.value, 1);
                        })
                      }
                    />
                    <span className="text-xs">–</span>
                    <Input
                      type="number"
                      min={1}
                      max={config.calendar.slotsPerDay}
                      aria-label={`${campus} khối ${bIdx + 1} tiết cuối`}
                      value={end}
                      onChange={(e) =>
                        patch((d) => {
                          d.campuses.sessionBlocks[campus][bIdx][1] = toInt(e.target.value, 1);
                        })
                      }
                    />
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      aria-label={`Xóa khối ${bIdx + 1} của ${campus}`}
                      onClick={() =>
                        patch((d) => {
                          d.campuses.sessionBlocks[campus].splice(bIdx, 1);
                        })
                      }
                    >
                      <Trash2 className="size-3.5" />
                    </Button>
                  </div>
                ))}
              </div>
            ))}
          </div>

          <div className="flex max-w-sm items-center gap-2">
            <Input
              placeholder="Tên cơ sở mới (vd: co so 3)"
              value={newCampusName}
              onChange={(e) => setNewCampusName(e.target.value)}
            />
            <Button type="button" variant="outline" size="sm" onClick={addCampus}>
              <Plus className="size-4" />
              Thêm cơ sở
            </Button>
          </div>
        </div>
      </Panel>

      {/* 5. Tham số bộ giải */}
      <Panel
        title="5. Tham số bộ giải CP-SAT (solver)"
        description="Giới hạn thời gian chạy, số luồng tìm kiếm và ngưỡng tổ hợp liên chương trình."
      >
        <div className="grid gap-3 md:grid-cols-3">
          <FormRow label="Thời gian giải tối đa (giây)">
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                value={config.solver.timeLimitSeconds}
                onChange={(e) =>
                  patch((d) => {
                    d.solver.timeLimitSeconds = toInt(e.target.value, 1);
                  })
                }
              />
            )}
          </FormRow>
          <FormRow label="Số luồng (workers)">
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                value={config.solver.numSearchWorkers}
                onChange={(e) =>
                  patch((d) => {
                    d.solver.numSearchWorkers = toInt(e.target.value, 1);
                  })
                }
              />
            )}
          </FormRow>
          <FormRow label="Giới hạn tổ hợp liên CTĐT">
            {(id) => (
              <Input
                id={id}
                type="number"
                min={1}
                value={config.solver.crossProgramCombinationLimit}
                onChange={(e) =>
                  patch((d) => {
                    d.solver.crossProgramCombinationLimit = toInt(e.target.value, 1);
                  })
                }
              />
            )}
          </FormRow>
        </div>
      </Panel>

      {/* 6. Bộ sinh đề xuất giờ rảnh */}
      <Panel
        title="6. Tham số bộ sinh đề xuất giờ rảnh (availabilityGenerator)"
        description="Khung buổi sáng/chiều/tối, trọng số nhóm (tổng phải bằng 100%) và xác suất sinh theo số khung đang bận."
      >
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-3">
            {Object.entries(ag.sessionBlocks).map(([bKey, block]) => (
              <div key={bKey} className="space-y-2 rounded-lg border p-3">
                <p className="text-sm font-semibold capitalize">{bKey}</p>
                <div className="grid grid-cols-2 gap-2">
                  <label className="text-xs">
                    Tiết đầu
                    <Input
                      type="number"
                      min={1}
                      max={config.calendar.slotsPerDay}
                      value={block.startPeriod}
                      onChange={(e) =>
                        patch((d) => {
                          d.availabilityGenerator.sessionBlocks[bKey].startPeriod = toInt(e.target.value, 1);
                        })
                      }
                    />
                  </label>
                  <label className="text-xs">
                    Tiết cuối
                    <Input
                      type="number"
                      min={1}
                      max={config.calendar.slotsPerDay}
                      value={block.endPeriod}
                      onChange={(e) =>
                        patch((d) => {
                          d.availabilityGenerator.sessionBlocks[bKey].endPeriod = toInt(e.target.value, 1);
                        })
                      }
                    />
                  </label>
                </div>
                <label className="block text-xs">
                  Nhóm ưu tiên
                  <NativeSelect
                    value={block.selectionGroup}
                    onChange={(e) =>
                      patch((d) => {
                        d.availabilityGenerator.sessionBlocks[bKey].selectionGroup = e.target.value;
                      })
                    }
                  >
                    {groupKeys.map((g) => (
                      <option key={g} value={g}>
                        {g}
                      </option>
                    ))}
                  </NativeSelect>
                </label>
              </div>
            ))}
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2 rounded-lg border p-3">
              <div className="flex items-center justify-between">
                <p className="text-sm font-medium">Trọng số nhóm (selectionGroupWeights)</p>
                <Badge variant={weightSum === 100 ? "secondary" : "destructive"}>
                  Tổng: {weightSum}%
                </Badge>
              </div>
              {Object.entries(ag.selectionGroupWeights).map(([gKey, wVal]) => (
                <FormRow key={gKey} label={`Nhóm ${gKey} (%)`}>
                  {(id) => (
                    <Input
                      id={id}
                      type="number"
                      min={0}
                      max={100}
                      value={wVal}
                      onChange={(e) =>
                        patch((d) => {
                          d.availabilityGenerator.selectionGroupWeights[gKey] = toInt(e.target.value, 0);
                        })
                      }
                    />
                  )}
                </FormRow>
              ))}
            </div>

            <div className="space-y-2 rounded-lg border p-3">
              <p className="text-sm font-medium">Xác suất sinh theo số khung đã bận (%)</p>
              {["0", "1", "2", "3OrMore"].map((stage) => (
                <FormRow key={stage} label={`Đã bận ${stage} khung`}>
                  {(id) => (
                    <Input
                      id={id}
                      type="number"
                      min={0}
                      max={100}
                      value={ag.generationChanceByBlockStage[stage]}
                      onChange={(e) =>
                        patch((d) => {
                          d.availabilityGenerator.generationChanceByBlockStage[stage] = toInt(e.target.value, 0);
                        })
                      }
                    />
                  )}
                </FormRow>
              ))}
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            <FormRow label="Số khung sinh tối đa / ngày">
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  min={1}
                  max={Object.keys(ag.sessionBlocks).length}
                  value={ag.maxGeneratedBlocksPerDay}
                  onChange={(e) =>
                    patch((d) => {
                      d.availabilityGenerator.maxGeneratedBlocksPerDay = toInt(e.target.value, 1);
                    })
                  }
                />
              )}
            </FormRow>
            <FormRow label="Ghi đè giờ rảnh cũ">
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={Boolean(ag.replaceExistingAvailability)}
                  onCheckedChange={(checked) =>
                    patch((d) => {
                      d.availabilityGenerator.replaceExistingAvailability = Boolean(checked);
                    })
                  }
                />
                <span>Thay thế giờ rảnh cũ khi tự sinh (bắt buộc bật ở bản hiện tại)</span>
              </label>
            </FormRow>
          </div>
        </div>
      </Panel>
    </div>
  );
}
