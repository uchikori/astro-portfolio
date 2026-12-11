<?php
// Local integration fixture; never modifies existing posts or sends mail.
if ( ! defined('WP_CLI') || ! WP_CLI || wp_get_environment_type() !== 'local' || site_url() !== 'http://shin-pf.local' ) {
    throw new RuntimeException('Local WordPress CLI required');
}
if (!function_exists('uchiwa_preview_snapshot') || !post_type_exists('web-tips')) {
    throw new RuntimeException('Preview plugin or real web-tips post type missing');
}
require_once ABSPATH . 'wp-admin/includes/post.php';
wp_set_current_user(1);
if (!current_user_can('edit_posts')) throw new RuntimeException('Local editor unavailable');
$id = 0;
$marker = 'UCHIWA-QA-' . bin2hex(random_bytes(12));
function uchiwa_qa_assert($condition, $label) {
    if (!$condition) throw new RuntimeException($label);
    echo 'PASS ' . $label . PHP_EOL;
}
try {
    $id = wp_insert_post(array(
        'post_type'=>'web-tips', 'post_status'=>'private', 'post_author'=>get_current_user_id(),
        'post_title'=>$marker . '-saved', 'post_content'=>'<p>' . $marker . '-saved-body</p>'
    ), true);
    if (is_wp_error($id)) { $id=0; throw new RuntimeException('Fixture creation failed'); }
    uchiwa_qa_assert(get_post_status($id)==='private', 'non-public test fixture');
    $original = get_post($id);
    $saved = uchiwa_preview_snapshot($id, false);
    uchiwa_qa_assert($saved && $saved['title']===$marker.'-saved', 'saved snapshot');
    // The same core API WordPress uses for storing autosaves.
    $auto = wp_create_post_autosave(array(
        'post_ID'=>$id, 'post_type'=>'web-tips', 'post_title'=>$marker.'-autosave',
        'post_content'=>'<p>'.$marker.'-autosave-body</p>', 'post_excerpt'=>''
    ));
    if (is_wp_error($auto) || !$auto) throw new RuntimeException('Autosave creation failed');
    $revision=wp_get_post_autosave($id, get_current_user_id());
    uchiwa_qa_assert($revision && (int)$revision->ID===(int)$auto, 'core autosave revision');
    $preview=uchiwa_preview_snapshot($id, true);
    uchiwa_qa_assert($preview && $preview['title']===$marker.'-autosave' && strpos($preview['content'],$marker.'-autosave-body')!==false, 'preview uses own autosave');
    clean_post_cache($id);
    $after=get_post($id);
    uchiwa_qa_assert($after->post_title===$original->post_title && $after->post_content===$original->post_content && $after->post_status==='private', 'saved parent unchanged');
    wp_set_current_user(0);
    uchiwa_qa_assert(uchiwa_preview_snapshot($id, true)===null, 'anonymous snapshot refused');
} finally {
    if (is_int($id) && $id>0) {
        wp_set_current_user(1);
        $fixture=get_post($id);
        if (!$fixture || $fixture->post_type!=='web-tips' || $fixture->post_title!==$marker.'-saved') {
            throw new RuntimeException('Fixture identity mismatch, refusing delete');
        }
        wp_delete_post($id, true);
        if (get_post($id)) throw new RuntimeException('Fixture cleanup failed');
        echo 'PASS own private fixture removed' . PHP_EOL;
    }
}
