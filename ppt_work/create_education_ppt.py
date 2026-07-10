from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt


TEMPLATE = Path(
    r"C:\Users\fj\WPSDrive\1636917743\WPS企业云盘\广东工业大学\我的企业文档\研究生学习\项目相关\无人机巡检\巡检教育系统介绍.pptx"
)
OUT = TEMPLATE.with_name("巡检教育系统介绍_教育功能展示版_含模拟航线任务.pptx")
SCREEN_DIR = Path(r"F:\FJsBrain\project\无人机智慧巡检平台\ppt_work\screenshots")

prs = Presentation(str(TEMPLATE))
sld_id_list = prs.slides._sldIdLst
for sld_id in list(sld_id_list):
    prs.part.drop_rel(sld_id.rId)
    sld_id_list.remove(sld_id)

W, H = prs.slide_width, prs.slide_height


def rgb(color):
    return RGBColor(*color)


def add_bg(slide, color=(245, 248, 252)):
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    bg.fill.solid()
    bg.fill.fore_color.rgb = rgb(color)
    bg.line.fill.background()


def textbox(slide, text, x, y, w, h, size=20, bold=False, color=(36, 48, 66), align=None):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    p = tf.paragraphs[0]
    if align:
        p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = "Microsoft YaHei"
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = rgb(color)
    return box


def add_band(slide, color=(21, 37, 60), height=0.52):
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(height))
    band.fill.solid()
    band.fill.fore_color.rgb = rgb(color)
    band.line.fill.background()


def add_title(slide, title, subtitle=None):
    add_band(slide)
    textbox(slide, title, 0.55, 0.12, 8.8, 0.35, size=18, bold=True, color=(255, 255, 255))
    if subtitle:
        textbox(slide, subtitle, 8.95, 0.17, 3.55, 0.28, size=9, color=(202, 213, 229), align=PP_ALIGN.RIGHT)


def add_footer(slide, page):
    textbox(slide, "无人机智慧巡检平台 · 教育版功能介绍", 0.55, 7.08, 5.5, 0.22, size=8, color=(105, 118, 136))
    textbox(slide, f"{page:02d}", 12.0, 7.08, 0.55, 0.22, size=8, bold=True, color=(105, 118, 136), align=PP_ALIGN.RIGHT)


def add_bullets(slide, items, x, y, w, h, size=15, color=(45, 56, 72)):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.text = item
        p.font.name = "Microsoft YaHei"
        p.font.size = Pt(size)
        p.font.color.rgb = rgb(color)
        p.space_after = Pt(8)
    return box


def add_pill(slide, text, x, y, w, color):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.38))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    shape.line.fill.background()
    textbox(slide, text, x + 0.08, y + 0.08, w - 0.16, 0.18, size=8, bold=True, color=(255, 255, 255), align=PP_ALIGN.CENTER)


def add_image(slide, img_path, x, y, w, h):
    img_path = Path(img_path)
    with Image.open(img_path) as im:
        iw, ih = im.size
    box_ratio = w / h
    img_ratio = iw / ih
    if img_ratio > box_ratio:
        width = Inches(w)
        height = Inches(w / img_ratio)
        left = Inches(x)
        top = Inches(y + (h - w / img_ratio) / 2)
    else:
        height = Inches(h)
        width = Inches(h * img_ratio)
        left = Inches(x + (w - h * img_ratio) / 2)
        top = Inches(y)
    border = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    border.fill.solid()
    border.fill.fore_color.rgb = rgb((255, 255, 255))
    border.line.color.rgb = rgb((210, 218, 230))
    border.line.width = Pt(1)
    slide.shapes.add_picture(str(img_path), left, top, width=width, height=height)


def new_slide(title, subtitle, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(slide)
    add_title(slide, title, subtitle)
    add_footer(slide, page)
    return slide


slide = prs.slides.add_slide(prs.slide_layouts[6])
add_bg(slide, (236, 244, 252))
accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(1.12))
accent.fill.solid()
accent.fill.fore_color.rgb = rgb((19, 41, 67))
accent.line.fill.background()
textbox(slide, "无人机巡检教育系统", 0.7, 1.45, 7.3, 0.75, size=34, bold=True, color=(21, 37, 60))
textbox(slide, "教育版功能展示与演示页面截图", 0.74, 2.25, 6.8, 0.36, size=17, color=(72, 88, 110))
add_pill(slide, "模拟训练", 0.78, 2.95, 1.18, (28, 132, 161))
add_pill(slide, "数据隔离", 2.1, 2.95, 1.18, (50, 96, 178))
add_pill(slide, "视频检测", 3.42, 2.95, 1.18, (221, 126, 47))
add_pill(slide, "航线教学", 4.74, 2.95, 1.18, (89, 139, 70))
add_image(slide, SCREEN_DIR / "01-education-mode-home.png", 6.85, 1.25, 5.65, 4.8)
textbox(slide, "基于当前开发服务器 http://localhost:3000/ 实机截图制作", 0.76, 6.55, 7.2, 0.3, size=11, color=(88, 104, 124))
add_footer(slide, 1)

slide = new_slide("一体化教育模式：与生产模式并行隔离", "模式入口与功能总览", 2)
add_image(slide, SCREEN_DIR / "01-education-mode-home.png", 0.65, 1.05, 6.3, 5.35)
textbox(slide, "关键能力", 7.25, 1.1, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "顶部明确标识“教育版”，支持生产/教育模式切换。",
        "教育模式保留任务资源、检测显示、数据存储等核心入口。",
        "模拟训练作为教育专属入口，只在教育模式下展示。",
        "前端页面围绕 data_scope=education 展示训练数据，降低生产数据误操作风险。",
    ],
    7.25,
    1.65,
    4.75,
    2.4,
    size=14,
)
textbox(slide, "展示价值", 7.25, 4.35, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["教师可用同一套系统讲解巡检全流程。", "学生可在不接入真实机场的情况下学习操作闭环。"], 7.25, 4.78, 4.75, 1.1, size=14)

slide = new_slide("模拟训练：场景化无人机操作教学", "训练场景、地图、视频与评分面板", 3)
add_image(slide, SCREEN_DIR / "02-simulation-dashboard.png", 0.65, 1.05, 7.1, 5.35)
textbox(slide, "页面特色", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "提供不同难度训练场景，覆盖施工场地、工业设施、安全监控等巡检主题。",
        "场景地图、设备状态、模拟视频流和实时评分集中在同一教学工作台。",
        "学生完成训练后可沉淀会话记录，便于复盘与考核。",
    ],
    8.05,
    1.55,
    4.3,
    2.05,
    size=14,
)
textbox(slide, "教学用途", 8.05, 4.1, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["适合课堂演示、课后练习、多人分组竞赛。", "训练前无需真实无人机、机场或外场环境。"], 8.05, 4.5, 4.3, 1.0, size=14)

slide = new_slide("模拟航线飞行：从启动到运行态闭环", "会话启动、运行状态与实时评分", 4)
add_image(slide, SCREEN_DIR / "02b-simulation-running.png", 0.65, 1.05, 7.1, 5.35)
textbox(slide, "闭环说明", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "选择训练场景后可启动训练会话，页面进入“运行中”状态。",
        "系统同步展示会话 ID、启动时间、运行控制和评分指标。",
        "后端仿真域可继续对接航点推进、OSD 推送、暂停/停止/完成评分。",
    ],
    8.05,
    1.55,
    4.3,
    2.2,
    size=14,
)
textbox(slide, "面向后续扩展", 8.05, 4.25, 2.6, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["可绑定教育航线，形成“航线列表 - 模拟飞行 - 会话评分”的教学闭环。"], 8.05, 4.65, 4.3, 0.8, size=14)

slide = new_slide("模拟航线飞行任务：创建后实时展示", "任务进行中、设备状态与评分联动", 5)
add_image(slide, SCREEN_DIR / "06-simulated-wayline-flight-task.png", 0.65, 1.05, 7.1, 5.35)
textbox(slide, "本次任务", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "选择 Construction Site Inspection 场景后点击“开始训练”，系统创建模拟航线飞行任务。",
        "任务进入“进行中/运行中”状态，地图区域同步展示模拟航线飞行视图。",
        "模拟机场、模拟无人机、电量、高度、速度等 OSD 状态实时呈现。",
        "实时评分面板展示完成度、安全性、效率、精准度，支持课堂考核和训练复盘。",
    ],
    8.05,
    1.55,
    4.3,
    2.65,
    size=14,
)
textbox(slide, "展示重点", 8.05, 4.75, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["该页用于说明“创建任务 - 飞行运行 - 状态反馈 - 评分记录”的完整教育训练闭环。"], 8.05, 5.15, 4.3, 0.85, size=14)

slide = new_slide("教育航线管理：训练航线独立维护", "教育 scope 航线列表与地图规划", 6)
add_image(slide, SCREEN_DIR / "03-wayline-education.png", 0.65, 1.05, 7.1, 5.35)
textbox(slide, "页面特色", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "航线管理页面在教育模式下显示教育版数据域。",
        "可围绕训练任务创建、导入和维护教学航线。",
        "地图规划、机场定位、无人机定位等工具保留真实系统交互习惯。",
    ],
    8.05,
    1.55,
    4.3,
    2.0,
    size=14,
)
textbox(slide, "隔离价值", 8.05, 4.05, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["学生练习不会污染生产航线。", "教师可准备标准航线用于统一考核。"], 8.05, 4.45, 4.3, 1.0, size=14)

slide = new_slide("教育数据存储：训练产物与生产数据隔离", "媒体、检测结果和文件树隔离展示", 7)
add_image(slide, SCREEN_DIR / "04-data-storage-education.png", 0.65, 1.05, 7.1, 5.35)
textbox(slide, "页面特色", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "页面顶部明确提示“当前显示教育版模拟数据”。",
        "文件、媒体、检测截图、报告等训练产物归入教育数据域。",
        "支持上传、新建文件夹、实时视频、云端文件等完整数据管理入口。",
    ],
    8.05,
    1.55,
    4.3,
    2.0,
    size=14,
)
textbox(slide, "管理价值", 8.05, 4.05, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["便于课程资料归档、学生作品留存和训练结果回放。"], 8.05, 4.45, 4.3, 0.75, size=14)

slide = new_slide("教育检测显示：预置视频源驱动 AI 检测", "本地视频播放入口与检测控制面板", 8)
add_image(slide, SCREEN_DIR / "05-detection-education-video.png", 0.65, 1.05, 7.1, 5.35)
textbox(slide, "页面特色", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "教育模式下新增“教育视频源”区域，由服务端白名单资产提供视频。",
        "视频播放、推流、检测任务、模型配置和结果面板在同一页面完成。",
        "检测回调可携带 education scope 与 simulation_session_id，用于训练结果归档。",
    ],
    8.05,
    1.55,
    4.3,
    2.15,
    size=14,
)
textbox(slide, "课堂价值", 8.05, 4.2, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["无需现场拉流即可演示 AI 检测流程。", "统一视频素材便于横向比较检测效果。"], 8.05, 4.6, 4.3, 1.0, size=14)

slide = new_slide("教育版功能闭环与后续演示重点", "从训练到检测再到数据沉淀", 9)
cards = [
    ("1", "选择教育模式", "统一入口切换，标识清晰"),
    ("2", "准备训练航线", "教育航线独立维护"),
    ("3", "启动模拟飞行", "场景、OSD、评分联动"),
    ("4", "播放预置视频", "本地素材驱动检测"),
    ("5", "沉淀训练数据", "媒体、报告、会话隔离归档"),
]
for i, (num, title, desc) in enumerate(cards):
    x = 0.75 + i * 2.38
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.35), Inches(2.0), Inches(2.0))
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb((255, 255, 255))
    shp.line.color.rgb = rgb((209, 218, 232))
    textbox(slide, num, x + 0.72, 1.55, 0.56, 0.4, size=22, bold=True, color=(35, 91, 154), align=PP_ALIGN.CENTER)
    textbox(slide, title, x + 0.16, 2.12, 1.68, 0.28, size=13, bold=True, color=(21, 37, 60), align=PP_ALIGN.CENTER)
    textbox(slide, desc, x + 0.18, 2.58, 1.64, 0.45, size=10, color=(85, 100, 120), align=PP_ALIGN.CENTER)
textbox(slide, "演示建议", 0.85, 4.0, 1.8, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "先从顶部模式切换说明生产/教育数据隔离，再进入模拟训练展示场景选择和运行态。",
        "随后打开航线管理、数据存储、检测显示，串起“航线 - 飞行 - 视频检测 - 结果归档”的课堂闭环。",
        "当前检测页已具备教育视频源入口；正式演示前需确认服务端预置视频资产可返回列表。",
    ],
    0.85,
    4.5,
    11.5,
    1.5,
    size=15,
)

prs.save(str(OUT))
print(OUT)
