import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fireEvent, render, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import LessonCard from "@/presentation/timetable/LessonCard";
import LessonGridBoard from "@/presentation/timetable/LessonGridBoard";

const lesson = {
  id: 1,
  classCode: "CSE1001-1",
  courseName: "Môn học thử",
  teacherType: "GUEST",
  teacherName: "Nguyễn Văn A",
  roomType: "LT",
  programLabel: "FTH",
  duration: 2,
};

const centeredRect = {
  left: 400,
  right: 500,
  top: 100,
  bottom: 160,
  width: 100,
  height: 60,
  x: 400,
  y: 100,
  toJSON: () => {},
};

beforeEach(() => {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: 1024 });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: 768 });
});

describe("LessonCard popup", () => {
  it("tô đỏ lớp do đơn vị khác điều phối khi lớp có xung đột", () => {
    const { container } = render(<LessonCard lesson={{
      ...lesson, boQua: true, hasProblem: true,
      problems: [{ id: "SINH_VIEN:1-2", type: "SINH_VIEN", sectionIds: [1, 2] }],
    }} />);
    const bar = container.querySelector(".lesson-bar");
    expect(bar.style.getPropertyValue("--lesson-color")).toBe("#dc2626");
    expect(bar).toHaveAttribute("draggable", "false");
    expect(bar).toHaveAccessibleName(/Trùng lịch sinh viên/);
  });

  it("mở bên phải khi chuột đi vào từ trái và bên trái khi đi vào từ phải", () => {
    const { container } = render(<LessonCard lesson={lesson} />);
    const bar = container.querySelector(".lesson-bar");
    bar.getBoundingClientRect = () => centeredRect;

    fireEvent.mouseEnter(bar, { clientX: 410 });
    expect(document.body.querySelector(".lesson-popover")).not.toHaveClass("flip-left");
    expect(document.body.querySelector(".lesson-popover")).toHaveClass("pass-through");

    fireEvent.click(bar);
    expect(document.body.querySelector(".lesson-popover")).toHaveClass("interactive");
    fireEvent.click(bar);
    fireEvent.mouseLeave(bar);
    fireEvent.mouseEnter(bar, { clientX: 490 });
    expect(document.body.querySelector(".lesson-popover")).toHaveClass("flip-left");
  });

  it("báo đúng buổi được bấm đúp mà không thay hành vi bấm đơn", () => {
    const onOpenManual = vi.fn();
    const { container } = render(<LessonCard lesson={lesson} onOpenManual={onOpenManual} />);
    const bar = container.querySelector(".lesson-bar");
    bar.getBoundingClientRect = () => centeredRect;

    fireEvent.click(bar);
    expect(document.body.querySelector(".lesson-popover")).toHaveClass("interactive");
    expect(onOpenManual).not.toHaveBeenCalled();
    fireEvent.doubleClick(bar);
    expect(onOpenManual).toHaveBeenCalledWith(lesson);
  });

  it("đổi phía để popup không tràn cạnh phải màn hình", () => {
    const { container } = render(<LessonCard lesson={lesson} />);
    const bar = container.querySelector(".lesson-bar");
    bar.getBoundingClientRect = () => ({
      ...centeredRect,
      left: 800,
      right: 900,
      x: 800,
    });

    fireEvent.mouseEnter(bar, { clientX: 810 });
    expect(document.body.querySelector(".lesson-popover")).toHaveClass("flip-left");
  });

  it("hiện chi tiết xung đột, gợi ý ô trống sửa nhanh và nút học chung", async () => {
    const onPlace = vi.fn().mockResolvedValue(undefined);
    const onHocChung = vi.fn().mockResolvedValue(undefined);
    const suggestSlots = vi.fn(() => [
      { slot: 12, label: "Thứ 3, tiết 1–2", inWindow: true, studentFree: true },
    ]);
    const conflicted = {
      ...lesson,
      problems: [
        {
          id: "CLASH:1-2",
          type: "CLASH",
          sectionIds: [1, 2],
          sections: [{ sectionId: 1, classCode: "CSE1001-1" }, { sectionId: 2, classCode: "CSE1002-1" }],
          when: "Thứ 2, tiết 1–2",
          detail: "Môn học thử / Môn khác — cùng Thứ 2, tiết 1–2.",
          coordinators: ["GV Điều phối"],
          sameCoordinator: true,
        },
      ],
    };

    const { container } = render(
      <LessonCard
        lesson={conflicted}
        suggestSlots={suggestSlots}
        onPlace={onPlace}
        onHocChung={onHocChung}
      />,
    );
    const bar = container.querySelector(".lesson-bar");
    bar.getBoundingClientRect = () => centeredRect;
    fireEvent.click(bar);

    const popover = document.body.querySelector(".lesson-popover");
    expect(popover).toHaveTextContent("Môn học thử / Môn khác — cùng Thứ 2, tiết 1–2.");
    expect(popover).toHaveTextContent("Liên hệ GV Điều phối");
    fireEvent.click(popover.querySelector(".tt-sug-btn"));
    await waitFor(() => expect(onPlace).toHaveBeenCalledWith(1, 12));

    fireEvent.click(bar);
    const reopened = document.body.querySelector(".lesson-popover");
    fireEvent.click(reopened.querySelector(".tt-hc-btn"));
    await waitFor(() => expect(onHocChung).toHaveBeenCalledWith([1, 2]));
  });

  it("báo lỗi inline khi xếp nhanh vào ô gợi ý bị từ chối", async () => {
    const onPlace = vi.fn().mockRejectedValue(new Error("Ô này vừa bị trùng phòng."));
    const conflicted = {
      ...lesson,
      problems: [
        {
          id: "CLASH:1-2",
          type: "CLASH",
          sectionIds: [1, 2],
          sections: [{ sectionId: 1, classCode: "CSE1001-1" }, { sectionId: 2, classCode: "CSE1002-1" }],
          when: "Thứ 2, tiết 1–2",
        },
      ],
    };

    const { container } = render(
      <LessonCard
        lesson={conflicted}
        suggestSlots={() => [{ slot: 12, label: "Thứ 3, tiết 1–2", inWindow: false, studentFree: true }]}
        onPlace={onPlace}
      />,
    );
    const bar = container.querySelector(".lesson-bar");
    bar.getBoundingClientRect = () => centeredRect;
    fireEvent.click(bar);
    fireEvent.click(document.body.querySelector(".tt-sug-btn"));
    await waitFor(() =>
      expect(document.body.querySelector(".tt-problem-err")).toHaveTextContent("Ô này vừa bị trùng phòng."),
    );
  });

  it("hiện hướng dẫn cụ thể khi không còn ô trống sạch và nút sửa cho DUPLICATE", () => {
    const onOpenManual = vi.fn();
    const conflicted = {
      ...lesson,
      problems: [
        {
          id: "CLASH:1-3",
          type: "CLASH",
          sectionIds: [1, 3],
          sections: [{ sectionId: 1, classCode: "CSE1001-1" }, { sectionId: 3, classCode: "CSE1003-1" }],
          when: "Thứ 2, tiết 1–2",
        },
        {
          id: "DUPLICATE:1-4",
          type: "DUPLICATE",
          sectionIds: [1, 4],
          sections: [{ sectionId: 1, classCode: "CSE1001-1" }, { sectionId: 4, classCode: "CSE1001-1" }],
          when: "Thứ 2, tiết 1–2",
        },
      ],
    };

    const { container } = render(
      <LessonCard
        lesson={conflicted}
        suggestSlots={() => []}
        onOpenManual={onOpenManual}
      />,
    );
    const bar = container.querySelector(".lesson-bar");
    bar.getBoundingClientRect = () => centeredRect;
    fireEvent.click(bar);
    const popover = document.body.querySelector(".lesson-popover");
    expect(popover).toHaveTextContent("Không còn ô trống sạch cho lớp này");
    expect(popover).toHaveTextContent("Mở đối chiếu / xóa dòng trùng →");
  });

  it("hiện nội dung chữ thích ứng trên thẻ ở chế độ lưới vừa màn hình (không cần bật detailed toàn màn hình)", () => {
    const { container } = render(<LessonCard lesson={lesson} detailed={false} />);
    const bar = container.querySelector(".lesson-bar");
    expect(bar).toHaveAttribute("data-short", "2");
    expect(bar.querySelector(".lb-body")).not.toBeNull();
    expect(bar.querySelector(".lb-code")).toHaveTextContent("CSE1001-1");
    expect(bar.querySelector(".lb-course")).toHaveTextContent("Môn học thử");
    expect(bar.querySelector(".lb-teacher")).toHaveTextContent("Nguyễn Văn A");
  });

  it("LessonGridBoard chế độ thường chia đều 7 ngày bằng 1fr vừa màn hình thay vì cột cố định 180px", () => {
    const { container } = render(
      <LessonGridBoard
        lessons={[
          { ...lesson, id: 1, day: 0, period: 1, duration: 2 },
          { ...lesson, id: 2, classCode: "CSE1002-1", courseName: "Môn 2", day: 0, period: 1, duration: 2 },
          { ...lesson, id: 3, classCode: "CSE1003-1", courseName: "Môn 3", day: 5, period: 0, duration: 3 },
        ]}
        numDays={7}
        slotsPerDay={12}
        detailed={false}
      />,
    );
    const table = container.querySelector(".schedv2-grid-table");
    expect(table).not.toHaveClass("detailed");
    expect(table.style.gridTemplateColumns).toContain("1fr");
    expect(table.style.gridTemplateColumns).not.toContain("360px");
    const dayHeaders = Array.from(container.querySelectorAll(".schedv2-grid-cell.day")).map((el) => el.textContent);
    expect(dayHeaders).toEqual(["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]);
    expect(container.querySelectorAll(".lesson-bar .lb-body")).toHaveLength(3);
  });

  it("thẻ đơn vị khác điều phối dùng bo góc vừa + viền nét đứt, không dùng border-radius 999px cắt chữ", () => {
    const { container } = render(
      <LessonCard lesson={{ ...lesson, boQua: true, courseName: "Lịch sử Đảng Cộng sản Việt Nam" }} />,
    );
    const bar = container.querySelector(".lesson-bar");
    expect(bar).toHaveClass("don-vi-khac");
    expect(bar).toHaveAttribute("draggable", "false");
    expect(bar.querySelector(".lb-course")).toHaveTextContent("Lịch sử Đảng Cộng sản Việt Nam");

    const css = readFileSync(resolve(process.cwd(), "src/styles.css"), "utf8");
    const dvkBlocks = css.match(/\.lesson-bar(?:\.detailed)?\.don-vi-khac\s*\{[^}]*\}/g) ?? [];
    expect(dvkBlocks.length).toBeGreaterThanOrEqual(2);
    for (const block of dvkBlocks) {
      expect(block).not.toContain("999px");
      expect(block).toContain("border-style: dashed");
      expect(block).toContain("border-radius: 6px");
    }
  });

  it("chống đè chữ trên thẻ 1–2 tiết bằng flex-shrink: 0 và line-clamp: 1 theo data-short", () => {
    const { container: c1 } = render(<LessonCard lesson={{ ...lesson, duration: 1 }} detailed={false} />);
    const { container: c2 } = render(<LessonCard lesson={{ ...lesson, duration: 2 }} detailed={true} />);
    expect(c1.querySelector(".lesson-bar")).toHaveAttribute("data-short", "1");
    expect(c2.querySelector(".lesson-bar")).toHaveAttribute("data-short", "2");

    const css = readFileSync(resolve(process.cwd(), "src/styles.css"), "utf8");
    const courseBlock = css.match(/\.lb-course\s*\{[^}]*\}/)?.[0] ?? "";
    const teacherBlock = css.match(/\.lb-teacher\s*\{[^}]*\}/)?.[0] ?? "";
    const short1Course = css.match(/\.lesson-bar\[data-short="1"\]\s+\.lb-course\s*\{[^}]*\}/)?.[0] ?? "";
    const short2Course = css.match(/\.lesson-bar\[data-short="2"\]\s+\.lb-course\s*\{[^}]*\}/)?.[0] ?? "";
    expect(courseBlock).toContain("flex-shrink: 0");
    expect(teacherBlock).toContain("flex-shrink: 0");
    expect(short1Course).toContain("-webkit-line-clamp: 1");
    expect(short2Course).toContain("-webkit-line-clamp: 1");
  });

  it("gộp thành 1 khối gợi ý duy nhất khi thẻ có nhiều vấn đề (x2) và hỗ trợ Xem thêm ô", () => {
    const suggestSlots = vi.fn(() => [
      { slot: 0, day: 0, label: "Thứ 2, tiết 1–3", inWindow: true, sameCampus: true, studentFree: true },
      { slot: 24, day: 2, label: "Thứ 4, tiết 1–3", inWindow: false, sameCampus: false, studentFree: true },
      { slot: 36, day: 3, label: "Thứ 5, tiết 1–3", inWindow: false, sameCampus: false, studentFree: true },
      { slot: 48, day: 4, label: "Thứ 6, tiết 1–3", inWindow: false, sameCampus: false, studentFree: true },
      { slot: 5, day: 0, label: "Thứ 2, tiết 6–8", inWindow: false, sameCampus: false, studentFree: true },
    ]);
    const multiProblemLesson = {
      ...lesson,
      id: 10,
      classCode: "BCE4005",
      courseName: "Thực tập tốt nghiệp",
      problems: [
        { id: "KHAC_CO_SO:6:5", type: "KHAC_CO_SO", sectionIds: [10, 11], detail: "Hai cơ sở trong Thứ 7" },
        { id: "SATURDAY_CONSENT:10", type: "SATURDAY_CONSENT", sectionIds: [10], detail: "Lớp xếp Thứ 7" },
      ],
    };

    const { container } = render(
      <LessonCard
        lesson={multiProblemLesson}
        suggestSlots={suggestSlots}
        onPlace={vi.fn()}
      />,
    );
    const bar = container.querySelector(".lesson-bar");
    bar.getBoundingClientRect = () => centeredRect;
    fireEvent.click(bar);

    const popover = document.body.querySelector(".lesson-popover");
    // Chỉ đúng 1 khối gợi ý duy nhất thay vì lặp 2 lần
    expect(popover.querySelectorAll(".tt-sug")).toHaveLength(1);
    expect(popover).toHaveTextContent("xử lý cùng lúc 2 vấn đề");
    expect(suggestSlots).toHaveBeenCalledWith(
      10,
      expect.objectContaining({
        problemTypes: expect.arrayContaining(["KHAC_CO_SO", "SATURDAY_CONSENT"]),
      }),
    );
    // Mặc định hiện 3 ô đầu + nút xem thêm 2 ô còn lại
    expect(popover.querySelectorAll(".tt-sug-btn")).toHaveLength(3);
    expect(popover).toHaveTextContent("cùng CS");
    const moreBtn = popover.querySelector(".tt-sug-more");
    expect(moreBtn).toHaveTextContent("+2 ô khác");
    fireEvent.click(moreBtn);
    expect(popover.querySelectorAll(".tt-sug-btn")).toHaveLength(5);
  });
});
