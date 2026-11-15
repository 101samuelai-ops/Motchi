import { Page, Row, Section, useText, type SettingsPaneProps } from "./SettingsPrimitives";
import { SmallButton } from "./SettingsControls";

/** Motchi ships the HUD and native companion as a single compatible release. */
export function UpdatesPane({ snapshot }: SettingsPaneProps) {
 const t=useText(snapshot);
 return <Page>
  <Section title={t("Motchi updates", "Motchi 更新")}>
   <Row title={t("HUD + companion", "HUD + 桌面伙伴")} subtitle={t("One release updates both apps together. Your projects, accounts, roles and microphone preference stay on this Mac.", "同一版本一起更新两个应用。项目、账户、角色与麦克风偏好保留在此 Mac 上。")}/>
   <Row title={t("Automatic updates", "自动更新")} subtitle={t("The production download channel is not configured. This build does not download or install updates.", "正式下载渠道尚未配置。此构建不会下载或安装更新。")}><SmallButton disabled>{t("Not configured", "尚未配置")}</SmallButton></Row>
  </Section>
  <Section title={t("When an update is available", "有新版本时")}>
   <Row title={t("Install the complete Motchi release", "安装完整 Motchi 版本")} subtitle={t("Use a verified paired release for this Mac. Finish active work and answer pending questions first. Keep a rollback copy of both apps; never replace just the HUD with upstream Agent HUD.", "使用此 Mac 对应的已验证成对发布。先完成正在运行的工作并回答待处理问题。保留两个应用的回滚副本；不要单独用上游 Agent HUD 替换 HUD。")}/>
   <Row title={t("Agensi skill updates", "Agensi 技能更新")} subtitle={t("Agensi delivers its newest approved skill when your agent next loads it. A skill update or GitHub source push does not update these desktop apps.", "Agensi 在智能体下次加载时提供最新审核通过的技能。技能更新或 GitHub 源码推送不会更新桌面应用。")}/>
  </Section>
 </Page>;
}
