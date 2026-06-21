<?php
$payload = $inputs ?? [];

function nested_value($payload, $key, $default = null) {
    return array_key_exists($key, $payload) ? $payload[$key] : $default;
}

$metadata = nested_value($payload, 'notice_metadata', []);
$template = nested_value($payload, 'notice_template', []);
$approval = nested_value($payload, 'publication_approval', []);
$noticeRedaction = nested_value($payload, 'notice_redaction', []);
$redaction = nested_value($payload, 'notice_prompt_redaction', nested_value($payload, 'llm_prompt_redaction', []));

$topic = trim((string) ($metadata['topic'] ?? nested_value($payload, 'topic', '')));
$audience = trim((string) ($metadata['audience'] ?? nested_value($payload, 'audience', '')));
$deadline = trim((string) ($metadata['deadline'] ?? nested_value($payload, 'deadline', '')));
$noticeType = trim((string) nested_value($payload, 'notice_type_resolved', nested_value($payload, 'notice_type', '核查通知')));

$deadlineConfirmed = $deadline !== '';
$templateFallback = (bool) ($template['fallback'] ?? false);
$containsSensitive = (bool) (
    ($noticeRedaction['contains_sensitive_data'] ?? false)
    || ($redaction['contains_sensitive_data'] ?? false)
);
$publishAllowed = (bool) ($approval['publish_allowed'] ?? false);
$publicationStatus = trim((string) ($approval['status'] ?? 'review_required'));
$humanReviewRequired = !$deadlineConfirmed || $templateFallback || $containsSensitive || !$publishAllowed;

$result = [
    'notice_status' => nested_value($payload, 'notice_status', nested_value($payload, 'status', 'unknown')),
    'notice_type_resolved' => $noticeType,
    'topic' => $topic,
    'audience' => $audience,
    'deadline' => $deadline,
    'deadline_confirmed' => $deadlineConfirmed,
    'notice_template_fallback' => $templateFallback,
    'contains_sensitive_data' => $containsSensitive,
    'publication_status' => $publicationStatus,
    'publish_allowed' => $publishAllowed,
    'human_review_required' => $humanReviewRequired,
    'review_reason' => $humanReviewRequired
        ? '通知元数据、模板、脱敏状态或发布审批需要人工确认。'
        : '通知元数据完整且发布审批通过。'
];

echo json_encode($result, JSON_UNESCAPED_UNICODE);
