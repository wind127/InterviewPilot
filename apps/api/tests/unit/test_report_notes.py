from retro_app.services.report_notes import render_report_notes_markdown


def test_render_report_notes_markdown_contains_core_sections():
    report = {
        'recording_id': 'rec-1',
        'experience_digest': '整体表现稳定。',
        'qa_pairs': [
            {
                'question_index': 1,
                'question': '请介绍项目中的幂等设计。',
                'answer': '我们基于文件哈希和任务表状态做幂等控制。',
                'topic_tag': 'backend',
            }
        ],
        'feedback': [
            {'title': '表达清晰', 'detail': '项目背景交代完整。'},
            {'title': '深度不足', 'detail': '缺少代价分析。'},
        ],
        'missing_points': [{'title': '深度不足', 'detail': '缺少代价分析。'}],
        'improvement_actions': [
            {'title': '补充指标', 'detail': '增加P95、错误率等量化结果。'},
            '准备缓存一致性反例。',
        ],
    }

    markdown = render_report_notes_markdown(report)

    assert '# 面经整理（基于录屏）' in markdown
    assert '回退转写或来源不明，待核对' in markdown
    assert '## 提取问答' in markdown
    assert '**回答**' in markdown
    assert '## 表现亮点' in markdown
    assert '## 待改进点（去重）' in markdown
    assert markdown.count('深度不足') == 1
    assert '补充指标：增加P95、错误率等量化结果。' in markdown
    assert '## 简历修改建议' not in markdown
    assert '## 模拟面试种子题' not in markdown
