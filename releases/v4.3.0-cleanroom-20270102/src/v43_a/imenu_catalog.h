static const char *const bird_en_values[] = { "V5.1", "V4_CAL", "RADAR1", "BIRDNP V2" };
static const char *const bird_en_details[] = { "V0 (V5.1)", "E75 Preview (V4_CAL)", "V2 (RADAR1, SD)", "V2 Fusion (BIRDNP V2)" };
static const char *const bird_zh_values[] = { "V5.1", "V4_CAL", "RADAR1", "V2联合" };
static const char *const bird_zh_details[] = { "V0 (V5.1)", "E75 (V4_CAL)", "V2 (RADAR1, SD卡)", "V2联合 (BIRDNP V2)" };
extern uint32_t z502_raw_precap_menu_get(void);
extern void z502_raw_precap_menu_pick(uint32_t);
static const char *const raw_en_values[] = { "Off", "RAW", "RAW+JPG" };
static const char *const raw_en_details[] = { "Off (Stock JPG)", "RAW only (14-bit HE)", "RAW+JPG (HE NEF + JPG)" };
static const char *const raw_zh_values[] = { "关", "仅RAW", "RAW+JPG" };
static const char *const raw_zh_details[] = { "关闭 (标准JPG)", "仅RAW (14位HE)", "RAW+JPG 双格式" };
extern uint32_t z502_raw_precap_burst_menu_get(void);
extern void z502_raw_precap_burst_menu_pick(uint32_t);
static const char *const burst_en_values[] = { "Stock", "1.0s", "2.0s", "3.0s" };
static const char *const burst_en_details[] = { "Stock (follows d3)", "1.0s (C15 15 / C30 30)", "2.0s (C15 30 / C30 60)", "C15 3.0s (45) / C30 cap 2.0s (60)" };
static const char *const burst_zh_values[] = { "默认", "1.0秒", "2.0秒", "3.0秒" };
static const char *const burst_zh_details[] = { "默认 (跟随d3设置)", "1.0秒 (C15 15张/C30 30张)", "2.0秒 (C15 30张/C30 60张)", "C15 3.0秒/C30上限2.0秒(60张)" };
extern uint32_t z502_lens_hud_menu_get(void);
extern void z502_lens_hud_menu_pick(uint32_t);
static const char *const lens_en_values[] = { "Off", "Focal", "Dist.", "Both" };
static const char *const lens_en_details[] = { "Off", "Focal length", "Focus distance", "Both" };
static const char *const lens_zh_values[] = { "关", "焦距", "距离", "全部" };
static const char *const lens_zh_details[] = { "关闭", "焦距", "距离", "全部" };
extern uint32_t video_cfg_get_log_mode(void);
extern void video_cfg_set_log_mode(uint32_t);
static const char *const log_en_values[] = { "N-Log", "S-Log3", "Log3G10" };
static const char *const log_en_details[] = { "N-Log", "S-Log3", "Log3G10" };
static const char *const log_zh_values[] = { "N-Log", "S-Log3", "Log3G10" };
static const char *const log_zh_details[] = { "N-Log", "S-Log3", "Log3G10" };
extern uint32_t video_cfg_get_gyro_mode(void);
extern void video_cfg_set_gyro_mode(uint32_t);
static const char *const gyro_en_values[] = { "Off", "Embed", "GCSV", "Both" };
static const char *const gyro_en_details[] = { "Off", "Embed in MOV", "Save GCSV file", "Both" };
static const char *const gyro_zh_values[] = { "关", "嵌入", "GCSV", "全部" };
static const char *const gyro_zh_details[] = { "关闭", "嵌入MOV", "另存GCSV", "全部" };
extern uint32_t video_cfg_get_bitrate_idx(void);
extern void video_cfg_set_bitrate_idx(uint32_t);
static const char *const bitrate_en_values[] = { "1.0x", "0.5x", "0.75x", "1.25x", "1.5x", "2.0x" };
static const char *const bitrate_en_details[] = { "1.0x", "0.5x", "0.75x", "1.25x", "1.5x", "2.0x" };
static const char *const bitrate_zh_values[] = { "1.0x", "0.5x", "0.75x", "1.25x", "1.5x", "2.0x" };
static const char *const bitrate_zh_details[] = { "1.0x", "0.5x", "0.75x", "1.25x", "1.5x", "2.0x" };
extern uint32_t video_cfg_get_orient_mode(void);
extern void video_cfg_set_orient_mode(uint32_t);
static const char *const orient_en_values[] = { "Off", "Auto", "90 CW", "270 CCW", "180" };
static const char *const orient_en_details[] = { "Off", "Auto (gravity)", "90 deg CW", "270 deg CCW", "180 deg" };
static const char *const orient_zh_values[] = { "关", "自动", "90度", "270度", "180度" };
static const char *const orient_zh_details[] = { "关闭", "自动", "顺时针90度", "270度", "180度" };

static const char *const standby_en_values[] = { "Off", "On" };
static const char *const standby_en_details[] = { "Off (follows c3)", "On (c3 No limit)" };
static const char *const standby_zh_values[] = { "关", "开" };
static const char *const standby_zh_details[] = { "关闭 (跟随c3设置)", "开 (c3待机不限时)" };

static const struct imenu_item items[] = {
    { z502_bird_model_get, z502_bird_model_set, 4u, 0u, 0x7020u, { { "Bird AF", "Bird AF Model", "Applies safely after closing i-menu.", bird_en_values, bird_en_details }, { "拍鸟模型", "拍鸟对焦模型", "退出快菜单后安全切换模型", bird_zh_values, bird_zh_details } } },
    { z502_raw_precap_menu_get, z502_raw_precap_menu_pick, 3u, 0u, 0x7021u, { { "RAW Pre", "Pre-release RAW", "Save RAW or RAW+JPG pre-release frames.", raw_en_values, raw_en_details }, { "RAW预拍", "RAW预拍摄", "拍摄前保留RAW或RAW+JPG照片", raw_zh_values, raw_zh_details } } },
    { z502_raw_precap_burst_menu_get, z502_raw_precap_burst_menu_pick, 4u, 0u, 0x7022u, { { "Pre Time", "Pre-release Burst Duration", "Fixed pre-release duration (C30 cap 2.0s)", burst_en_values, burst_en_details }, { "预拍时长", "预拍时长扩展", "固定预拍秒数 (C30上限2.0秒)", burst_zh_values, burst_zh_details } } },
    { z502_lens_hud_menu_get, z502_lens_hud_menu_pick, 4u, 0u, 0x7023u, { { "Lens Info", "Lens Information Display", "Show focal length and focus distance live.", lens_en_values, lens_en_details }, { "镜头信息", "镜头信息显示", "实时显示焦距与对焦距离", lens_zh_values, lens_zh_details } } },
    { video_cfg_get_log_mode, video_cfg_set_log_mode, 3u, 1u, 0x7024u, { { "Log", "Video Log Profile", "Select the 10-bit H.265 Log profile.", log_en_values, log_en_details }, { "Log模式", "视频Log模式", "切换10位H.265视频Log模式", log_zh_values, log_zh_details } } },
    { video_cfg_get_gyro_mode, video_cfg_set_gyro_mode, 4u, 0u, 0x7025u, { { "Gyro", "Gyroscope Data Recording", "Store motion data in MOV or a GCSV file.", gyro_en_values, gyro_en_details }, { "角速度", "角速度数据", "将角速度写入视频或GCSV文件", gyro_zh_values, gyro_zh_details } } },
    { video_cfg_get_bitrate_idx, video_cfg_set_bitrate_idx, 6u, 0u, 0x7026u, { { "Bit Rate", "Video Bit Rate", "Scale the recording bit rate.", bitrate_en_values, bitrate_en_details }, { "视频码率", "视频码率设置", "调整视频文件的码率", bitrate_zh_values, bitrate_zh_details } } },
    { video_cfg_get_orient_mode, video_cfg_set_orient_mode, 5u, 0u, 0x7027u, { { "Video Dir", "Video Orientation", "Save automatic or fixed orientation.", orient_en_values, orient_en_details }, { "视频方向", "视频方向设置", "按重力或指定角度保存视频方向", orient_zh_values, orient_zh_details } } },
    { z502_standby_queued_get, z502_standby_queued_set, 2u, 0u, 0x7028u, { { "No Standby", "Keep Awake (No Standby)", "Override c3 standby timer to No limit.", standby_en_values, standby_en_details }, { "不进入待机", "不进入待机", "开:不按c3待机时长进入待机", standby_zh_values, standby_zh_details } } },
};
static const uint8_t layout[2][IMENU_EXTENSION_TILES] = {
    { 0, 1, 2, 3, 8 },
    { 4, 5, 6, 7, 3 },
};
static const uint8_t layout_counts[2] = { 5, 5 };
static const char *const recording_message[2] = { "Locked while recording", "录制时不能更改" };
static const struct imenu_rect extension_rects[2][IMENU_EXTENSION_TILES] = {
    { { 0, 354, 120, 72 }, { 120, 354, 120, 72 }, { 240, 354, 120, 72 }, { 360, 354, 120, 72 }, { 480, 354, 120, 72 } },
    { { 224, 645, 96, 58 }, { 320, 645, 96, 58 }, { 416, 645, 96, 58 }, { 512, 645, 96, 58 }, { 608, 645, 96, 58 } },
};
