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
OUT = TEMPLATE.with_name("巡检教育系统介绍_教育功能展示版_任务规划模拟航线视频绑定版_v3.pptx")
SCREEN_DIR = Path(r"F:\FJsBrain\project\无人机智慧巡检平台\ppt_work\screenshots_new")
OLD_SCREEN_DIR = Path(r"F:\FJsBrain\project\无人机智慧巡检平台\ppt_work\screenshots")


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


def textbox(slide, text, x, y, w, h, size=18, bold=False, color=(36, 48, 66), align=None):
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


def add_bullets(slide, items, x, y, w, h, size=14):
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
        p.font.color.rgb = rgb((45, 56, 72))
        p.space_after = Pt(7)
    return box


def add_title(slide, title, subtitle=None):
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(0.58))
    band.fill.solid()
    band.fill.fore_color.rgb = rgb((19, 41, 67))
    band.line.fill.background()
    textbox(slide, title, 0.55, 0.13, 8.8, 0.34, size=18, bold=True, color=(255, 255, 255))
    if subtitle:
        textbox(slide, subtitle, 8.55, 0.16, 3.95, 0.28, size=9, color=(202, 213, 229), align=PP_ALIGN.RIGHT)


def add_footer(slide, page):
    textbox(slide, "无人机智慧巡检平台 · 教育版功能介绍", 0.55, 7.08, 5.8, 0.22, size=8, color=(105, 118, 136))
    textbox(slide, f"{page:02d}", 12.0, 7.08, 0.55, 0.22, size=8, bold=True, color=(105, 118, 136), align=PP_ALIGN.RIGHT)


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
cover = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(1.12))
cover.fill.solid()
cover.fill.fore_color.rgb = rgb((19, 41, 67))
cover.line.fill.background()
textbox(slide, "无人机巡检教育系统", 0.7, 1.3, 7.2, 0.76, size=34, bold=True, color=(21, 37, 60))
textbox(slide, "任务规划驱动的模拟航线飞行与检测教学闭环", 0.74, 2.12, 7.2, 0.38, size=16, color=(72, 88, 110))
add_pill(slide, "任务规划", 0.78, 2.82, 1.18, (28, 132, 161))
add_pill(slide, "模拟机场", 2.1, 2.82, 1.18, (50, 96, 178))
add_pill(slide, "航线飞行", 3.42, 2.82, 1.18, (221, 126, 47))
add_pill(slide, "视频检测", 4.74, 2.82, 1.18, (89, 139, 70))
add_image(slide, SCREEN_DIR / "20_mission_planning_entry_detection_server_video.png", 6.85, 1.2, 5.65, 4.82)
textbox(slide, "基于开发服务器 http://localhost:3000/ 实机截图制作", 0.76, 6.55, 7.2, 0.3, size=11, color=(88, 104, 124))
add_footer(slide, 1)

slide = new_slide("教育模式入口：复用真实任务规划界面", "不再以独立模拟训练页作为主入口", 2)
add_image(slide, SCREEN_DIR / "20_mission_planning_entry_detection_server_video.png", 0.65, 1.02, 6.55, 5.35)
textbox(slide, "设计定位", 7.55, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "教育模式直接进入 mission-planning，沿用真实航线规划、飞行计划和飞行监控操作习惯。",
        "顶部显示“教育版”，侧边栏保留任务资源与检测任务，降低教学和生产之间的认知割裂。",
        "底层 simulation 域只作为模拟机场、视频资产和会话接口，不作为用户主工作台。",
    ],
    7.55,
    1.55,
    4.6,
    2.45,
)
textbox(slide, "展示重点", 7.55, 4.32, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["教师演示时从任务规划开始，学生学习的就是后续生产环境会使用的同一套流程。"], 7.55, 4.72, 4.6, 0.9)

slide = new_slide("创建模拟航线任务：选择模拟机场", "模拟机场作为教育设备进入飞行计划弹窗", 3)
add_image(slide, SCREEN_DIR / "05_simulated_dock_option.png", 0.65, 1.02, 7.1, 5.35)
textbox(slide, "页面行为", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "飞行计划弹窗显示 1/2 机场在线，模拟机场 SIM-DOCK-001 与真实机场并列展示。",
        "教育模式下选择模拟机场不会触发真实 DJI 机场任务下发。",
        "计划名称、执行时间、安全参数、模拟飞行开关保持与真实任务一致。",
    ],
    8.05,
    1.55,
    4.3,
    2.1,
)
textbox(slide, "隔离价值", 8.05, 4.12, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["模拟机场由教育数据域注入，学生练习不会污染生产设备任务。"], 8.05, 4.52, 4.3, 0.75)

slide = new_slide("绑定航线与画面：形成模拟飞行任务", "教育模式固定通过模拟机场执行", 4)
add_image(slide, SCREEN_DIR / "21_simulation_flight_modal_detection_video_asset.png", 0.65, 1.02, 7.1, 5.35)
textbox(slide, "任务配置", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "教育模式下模拟飞行配置默认可用，计划弹窗中出现“模拟飞行画面”绑定字段。",
        "模拟飞行开关在教育模式下固定启用，页面明确提示由模拟机场上报虚拟任务进度、OSD 与无人机位置。",
        "视频选项来自服务端白名单资产，不允许前端提交任意本地路径。",
        "下发任务会调用教育仿真会话接口，绑定 dockSn、droneSn、waylineId、视频场景和 education scope。",
    ],
    8.05,
    1.55,
    4.3,
    2.25,
)
textbox(slide, "教学价值", 8.05, 4.25, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["学生按真实任务步骤完成“选机场、选航线、下发任务”的完整练习。"], 8.05, 4.65, 4.3, 0.8)

slide = new_slide("任务执行中：模拟机场上报虚拟任务进度", "计划列表展示教育模拟航线飞行任务", 5)
add_image(slide, SCREEN_DIR / "15_sim_task_after_dispatch.png", 0.65, 1.02, 7.1, 5.35)
textbox(slide, "运行态展示", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "下发后计划进入“执行中”，页面提示“模拟机场已开始执行航线任务”。",
        "后端 FlightSimulator 推进航点并上报虚拟无人机位置、OSD 和 flighttask_progress。",
        "前端继续复用飞行计划、飞行监控、设备状态等真实页面展示任务进度。",
    ],
    8.05,
    1.55,
    4.3,
    2.45,
)
textbox(slide, "注意事项", 8.05, 4.45, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["当前演示航线为 0 航点样例；正式课程可准备带航点的标准航线以展示地图轨迹推进。"], 8.05, 4.85, 4.3, 0.9)

slide = new_slide("飞行实时画面：复用检测显示页面", "教育视频源承载模拟飞行画面与检测入口", 6)
add_image(slide, SCREEN_DIR / "22_detection_display_loaded_education_video.png", 0.65, 1.02, 7.1, 5.35)
textbox(slide, "页面行为", 8.05, 1.05, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "检测显示页面在教育模式下出现“教育视频源”，用于播放服务端白名单预置视频。",
        "任务规划中选定的 construction_site.mp4 会在检测显示页作为教育视频源自动选中。",
        "AI 检测配置、实时结果、目标列表和日志下载仍复用原检测显示工作区。",
    ],
    8.05,
    1.55,
    4.3,
    2.25,
)
textbox(slide, "演示条件", 8.05, 4.25, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(slide, ["本次截图环境已通过 Detection Server 白名单视频接口加载本地 MP4，页面显示教育视频播放中。"], 8.05, 4.65, 4.3, 0.9)

slide = new_slide("教育航线与数据存储：与生产数据隔离", "航线、媒体、检测结果和报告均走教育数据域", 7)
add_image(slide, OLD_SCREEN_DIR / "03-wayline-education.png", 0.65, 1.02, 5.6, 4.45)
add_image(slide, OLD_SCREEN_DIR / "04-data-storage-education.png", 6.58, 1.02, 5.6, 4.45)
textbox(slide, "隔离策略", 0.85, 5.72, 2.2, 0.3, size=16, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "教育模式下航线列表、数据存储、检测结果和报告通过 data_scope=education 与生产数据隔离。",
        "生产模式不展示教育航线，教育模式不展示生产任务产物，隔离由服务端查询与写入共同保证。",
    ],
    2.35,
    5.68,
    9.7,
    0.9,
    size=13,
)

slide = new_slide("教育版模拟飞行闭环", "任务规划 - 模拟机场 - 虚拟进度 - 检测显示 - 数据归档", 8)
cards = [
    ("1", "任务规划", "创建航线与飞行计划"),
    ("2", "模拟机场", "下发到 SIM-DOCK-001"),
    ("3", "虚拟上报", "任务进度与无人机位置"),
    ("4", "检测显示", "播放绑定预置视频"),
    ("5", "数据归档", "教育 scope 独立存储"),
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
textbox(slide, "当前设计结论", 0.85, 4.08, 2.2, 0.35, size=20, bold=True, color=(21, 37, 60))
add_bullets(
    slide,
    [
        "模拟训练不再作为独立页面交付给用户，而是成为教育模式下真实业务页面的模拟执行能力。",
        "模拟机场项目继续保留为联调工具；产品内以 simulation 域提供受控接口和虚拟数据。",
        "正式演示前建议准备带航点的教育航线，并启动检测服务与预置视频资产服务。",
    ],
    0.85,
    4.58,
    11.4,
    1.45,
    size=15,
)

prs.save(str(OUT))
print(OUT)
