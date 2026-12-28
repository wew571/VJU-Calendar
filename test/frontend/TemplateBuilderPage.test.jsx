import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import TemplateBuilderPage from "@/presentation/pages/TemplateBuilderPage";
import { parseClipboardTsv } from "@/presentation/template/templateColumns";

const mocks = vi.hoisted(() => ({
  doImportCommit: vi.fn(),
  exportTemplateXlsx: vi.fn(),
  getTemplateMeta: vi.fn(),
  parseTemplateFile: vi.fn(),
  getTemplateFromCurrent: vi.fn(),
  previewTemplateImport: vi.fn(),
}));

vi.mock("@/context/AppDataContext", () => ({
  useAppData: () => ({
    data: { classes: [] },
    doImportCommit: mocks.doImportCommit,
  }),
}));

vi.mock("@/services/schedulerService", () => ({
  exportTemplateXlsx: mocks.exportTemplateXlsx,
  getTemplateMeta: mocks.getTemplateMeta,
  parseTemplateFile: mocks.parseTemplateFile,
  getTemplateFromCurrent: mocks.getTemplateFromCurrent,
  previewTemplateImport: mocks.previewTemplateImport,
}));

describe("TemplateBuilderPage (Mẫu thời khóa biểu)", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    mocks.exportTemplateXlsx.mockResolvedValue("FATE.TKB.HK1.xlsx");
    mocks.getTemplateMeta.mockResolvedValue({
      defaultSemester: "HỌC KỲ 1 NĂM HỌC 2026-2027",
      sampleRows: [
        {
          tt: "1",
          courseCode: "FTH2002",
          courseName: "Sinh học người",
          credits: "2",
          classCode: "FTH2002",
          cohort: "VJU2025",
          program: "FTH",
          teacherName: "Nguyễn Đình Thắng",
        },
      ],
    });
  });

  it("renders blank 27-col template download link for any role without manage_data button for viewer", () => {
    render(<TemplateBuilderPage role="viewer" currentUser={{ id: 99 }} />);

    const blankLink = screen.getByRole("link", { name: /Tải khuôn trống/i });
    expect(blankLink.getAttribute("href")).toContain("/api/manual/template/blank.xlsx");
    expect(screen.queryByRole("button", { name: /Đưa vào Dữ liệu học phần/i })).toBeNull();
  });

  it("edits cells inline, exports the edited rows, and saves draft in localStorage", async () => {
    render(<TemplateBuilderPage role="gdct" currentUser={{ id: 42 }} />);

    const codeInput = screen.getByLabelText("Mã học phần dòng 1");
    const nameInput = screen.getByLabelText("Tên học phần dòng 1");
    const teacherInput = screen.getByLabelText("Họ và tên dòng 1");

    fireEvent.change(codeInput, { target: { value: "FTH2002" } });
    fireEvent.change(nameInput, { target: { value: "Sinh học người" } });
    fireEvent.change(teacherInput, { target: { value: "TS. Vũ Văn In" } });

    fireEvent.click(screen.getByRole("button", { name: /Xuất file \.xlsx/i }));

    await waitFor(() => {
      expect(mocks.exportTemplateXlsx).toHaveBeenCalledTimes(1);
    });
    const [sem, exportedRows] = mocks.exportTemplateXlsx.mock.calls[0];
    expect(sem).toContain("2026-2027");
    expect(exportedRows).toHaveLength(1);
    expect(exportedRows[0].courseCode).toBe("FTH2002");
    expect(exportedRows[0].courseName).toBe("Sinh học người");
    expect(exportedRows[0].teacherName).toBe("TS. Vũ Văn In");

    const saved = JSON.parse(window.localStorage.getItem("vju_template_builder_draft_v1_42"));
    expect(saved.rows[0].courseCode).toBe("FTH2002");
  });

  it("allows assistant to push drafted template directly to 2-step import preview and commit", async () => {
    const onOpenManual = vi.fn();
    mocks.previewTemplateImport.mockResolvedValue({
      importId: "imp-123",
      existingCount: 5,
      summary: {
        soLopDungDuoc: 1,
        soHocPhan: 1,
        soGiangVien: 1,
        soChuongTrinh: 1,
        soLopDaCoGio: 0,
        soLopChuaCoGio: 1,
      },
      mergePreview: { soLopThem: 1, soLopTrung: 0 },
    });
    mocks.doImportCommit.mockResolvedValue({});

    render(
      <TemplateBuilderPage
        role="assistant"
        currentUser={{ id: 1 }}
        onOpenManualAfterImport={onOpenManual}
      />,
    );

    fireEvent.change(screen.getByLabelText("Tên học phần dòng 1"), {
      target: { value: "Sinh học người" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Đưa vào Dữ liệu học phần/i }));

    await waitFor(() => {
      expect(mocks.previewTemplateImport).toHaveBeenCalledTimes(1);
    });
    fireEvent.click(screen.getByRole("button", { name: /Gộp thêm/i }));
    await waitFor(() => {
      expect(mocks.doImportCommit).toHaveBeenCalledWith("merge", "imp-123");
      expect(onOpenManual).toHaveBeenCalledTimes(1);
    });
  });

  it("parses Excel clipboard TSV including quoted multiline time cells", () => {
    const matrix = parseClipboardTsv('1\tFTH2002\t"Sinh học\nngười"\t2\r\n2\tSAS2007\tSinh học tế bào\t2\r\n');
    expect(matrix).toEqual([
      ["1", "FTH2002", "Sinh học\nngười", "2"],
      ["2", "SAS2007", "Sinh học tế bào", "2"],
    ]);
  });
});
