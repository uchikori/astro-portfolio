<?php
/**
 * Plugin Name: UCHIWA Local Astro Preview
 * Description: Local-only, short-lived preview snapshots for the Astro development server.
 */
if (!defined('ABSPATH')) exit;
if (wp_get_environment_type() !== 'local' || wp_parse_url(site_url(), PHP_URL_HOST) !== 'shin-pf.local') return;

function uchiwa_preview_headers() {
    nocache_headers();
    header('Referrer-Policy: no-referrer');
    header('X-Robots-Tag: noindex, nofollow, noarchive');
}
function uchiwa_preview_snapshot($post_id, $with_autosave) {
    $source = get_post($post_id);
    if (!$source || $source->post_type !== 'web-tips' || !current_user_can('edit_post', $post_id)) return null;
    if (!in_array($source->post_status, array('publish', 'draft', 'pending', 'future', 'private'), true)) return null;
    $parent = clone $source;
    if ($with_autosave) {
        $revision = wp_get_post_autosave($post_id, get_current_user_id());
        if ($revision && (int)$revision->post_parent === $post_id) {
            $source = clone $source;
            foreach (array('post_content','post_title','post_excerpt') as $field) $source->$field = $revision->$field;
        }
    }
    global $post;
    $previous = $post;
    $post = $source;
    setup_postdata($post);
    try {
        $terms = get_the_terms($post_id, 'class');
        $classes = array();
        if (is_array($terms)) foreach ($terms as $term) {
            $classes[] = array('id'=>(int)$term->term_id, 'name'=>$term->name, 'slug'=>$term->slug, 'count'=>(int)$term->count);
        }
        $thumbnail = get_post_thumbnail_id($post_id);
        return array(
            'id'=>$post_id, 'title'=>$source->post_title,
            'content'=>apply_filters('the_content', $source->post_content),
            'excerpt'=>$source->post_excerpt, 'date'=>get_post_time(DATE_ATOM, false, $parent),
            'modified'=>get_post_modified_time(DATE_ATOM, false, $parent),
            'thumbnailUrl'=>$thumbnail ? wp_get_attachment_url($thumbnail) : null,
            'thumbnailAlt'=>$thumbnail ? (string)get_post_meta($thumbnail, '_wp_attachment_image_alt', true) : '',
            'classes'=>$classes, 'status'=>$parent->post_status
        );
    } finally {
        $post = $previous;
        if ($post instanceof WP_Post) setup_postdata($post);
    }
}

function uchiwa_local_preview_redirect() {
    if (!isset($_GET['preview']) || $_GET['preview'] !== 'true') return;
    $id = absint($_GET['preview_id'] ?? $_GET['p'] ?? get_queried_object_id());
    if (!$id || get_post_type($id) !== 'web-tips') return;
    uchiwa_preview_headers();
    if (!is_user_logged_in() || !current_user_can('edit_post', $id)) wp_die('Preview permission required.', '', array('response'=>403));
    $with_autosave = isset($_GET['preview_id']) || isset($_GET['preview_nonce']);
    if ($with_autosave && (!isset($_GET['preview_id'], $_GET['preview_nonce']) ||
        absint($_GET['preview_id']) !== $id || !wp_verify_nonce(sanitize_text_field(wp_unslash($_GET['preview_nonce'])), 'post_preview_'.$id))) {
        wp_die('Invalid preview nonce.', '', array('response'=>403));
    }
    $data = uchiwa_preview_snapshot($id, $with_autosave);
    if (!$data) wp_die('Preview unavailable.', '', array('response'=>404));
    $ticket = bin2hex(random_bytes(32));
    $key = 'uchiwa_preview_' . hash('sha256', $ticket);
    if (!set_transient($key, array('expires'=>time()+900, 'data'=>$data), 900)) {
        wp_die('Could not create preview.', '', array('response'=>503));
    }
    // Only the fixed loopback server can be the redirect destination.
    wp_redirect(add_query_arg(array('id'=>$id, 'ticket'=>$ticket), 'http://127.0.0.1:8000/preview/'), 302);
    exit;
}
add_action('template_redirect', 'uchiwa_local_preview_redirect', 1);

function uchiwa_local_preview_read() {
    uchiwa_preview_headers();
    // Local router and Astro are on this PC; no cross-origin client API.
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' ||
        !in_array($_SERVER['REMOTE_ADDR'] ?? '', array('127.0.0.1', '::1'), true) ||
        isset($_SERVER['HTTP_ORIGIN'])) wp_send_json_error(null, 403);
    $ticket = $_POST['ticket'] ?? '';
    $id = absint($_POST['id'] ?? 0);
    if (!is_string($ticket) || !preg_match('/^[a-f0-9]{64}$/D', $ticket) || !$id) wp_send_json_error(null, 400);
    $entry = get_transient('uchiwa_preview_' . hash('sha256', $ticket));
    if (!is_array($entry) || ($entry['expires'] ?? 0) < time() || (int)($entry['data']['id'] ?? 0) !== $id) wp_send_json_error(null, 404);
    wp_send_json_success($entry['data']);
}
add_action('wp_ajax_uchiwa_local_preview_read', 'uchiwa_local_preview_read');
add_action('wp_ajax_nopriv_uchiwa_local_preview_read', 'uchiwa_local_preview_read');
