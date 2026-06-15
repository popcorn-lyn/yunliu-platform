"""Formal notice drafting helpers."""

from datetime import datetime

def build_notice_text(topic: str, audience: str, deadline: str) -> str:
    topic = (topic or "报送就业相关材料").strip()
    audience = (audience or "各学部、学院").strip()
    deadline = (deadline or "规定时间前").strip()

    return (
        f"关于{topic}的通知\n\n"
        f"{audience}：\n\n"
        f"为准确掌握毕业生就业工作进展，提升就业数据统计与分析质量，请各单位按要求完成{topic}相关工作。"
        f"现将有关事项通知如下：\n\n"
        "一、报送内容\n"
        "请各单位认真核对毕业生就业去向、签约状态、升学出国、待就业及未登记等信息，确保数据真实、完整、准确。\n\n"
        "二、报送要求\n"
        f"请于{deadline}完成报送。数据报送前应做好学院内部审核，发现异常字段、重复记录或信息缺失的，应及时更正。\n\n"
        "三、工作要求\n"
        "请各单位高度重视毕业生就业数据报送工作，明确专人负责，持续跟进未落实毕业生情况，分类做好就业指导、岗位推荐和政策咨询服务。\n\n"
        "学生服务中心（学生就业指导中心）\n"
        f"{datetime.now().strftime('%Y年%m月%d日')}"
    )


