<?php
$payload = $inputs ?? [];

function pick_value($payload, $key, $default) {
    return array_key_exists($key, $payload) ? $payload[$key] : $default;
}

$retrievalStatus = (string) pick_value($payload, 'retrieval_status', 'not_found');
$handoffRequired = (bool) pick_value($payload, 'handoff_required', true);
$citations = pick_value($payload, 'citations', []);
$redaction = pick_value($payload, 'redaction', []);
$citationCount = is_array($citations) ? count($citations) : 0;
$containsSensitive = (bool) ($redaction['contains_sensitive_data'] ?? false);

$shouldHandoff = $retrievalStatus !== 'hit' || $handoffRequired || $citationCount === 0 || $containsSensitive;

if ($containsSensitive) {
    $reason = '问题包含敏感信息，已脱敏，需提示用户不要复述原值。';
} elseif ($retrievalStatus !== 'hit' || $citationCount === 0) {
    $reason = '知识库未命中或缺少引用，需转人工确认。';
} elseif ($handoffRequired) {
    $reason = '插件明确要求转人工。';
} else {
    $reason = '知识库命中且引用完整，可基于来源答复。';
}

$result = [
    'consult_status' => pick_value($payload, 'consult_status', pick_value($payload, 'status', 'unknown')),
    'retrieval_status' => $retrievalStatus,
    'citation_count' => $citationCount,
    'contains_sensitive_data' => $containsSensitive,
    'handoff_required' => $shouldHandoff,
    'route' => $shouldHandoff ? 'human_consult_handoff' : 'llm_consult_answer_polisher',
    'reason' => $reason
];

echo json_encode($result, JSON_UNESCAPED_UNICODE);
