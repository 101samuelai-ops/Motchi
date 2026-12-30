/* Frozen typed RPC contract shared by Desktop, Bubble, and future thin mobile clients. */
export type WorkbenchRpcMethod =
  | "snapshot"
  | "enquire"
  | "cancel_enquiry"
  | "chat_meta"
  | "chat_branch"
  | "chat_compact"
  | "chat_clear"
  | "chat_archive"
  | "register"
  | "project_groups"
  | "configure_routing"
  | "route_status"
  | "route_task"
  | "coordinate_task"
  | "draft"
  | "edit"
  | "cancel"
  | "claim"
  | "receipt"
  | "refresh_receipt"
  | "send_mailbox"
  | "send_local_hermes"
  | "reply"
  | "confirm_work"
  | "discard_work"
  | "undo_checklist_change"
  | "roles"
  | "generate_role_prompt"
  | "save_orchestra_team"
  | "start_workflow"
  | "cancel_workflow"
  | "wake_capabilities"
  | "enroll_wake"
  | "enroll_wake_session"
  | "revoke_wake_session"
  | "claim_wake"
  | "wake_receipt"
  | "hermes_gateway_status"
  | "bootstrap_hermes_session"
  | "pickup_hermes_plane"
  | "search_github_skills"
  | "search_github_repos"
  | "download_github_skill"
  | "download_github_repo"
  | "list_downloaded_skills"
  | "preview_downloaded_skill"
  | "apply_slash_action"
  | "run_antigravity_slash"
  | "confirm_project_folder"
  | "hub_account"
  | "check_updates"
  | "orch_map_snapshot"
  | "orch_gate_resolve"
  | "orch_dispatch_reconcile"
  | "orch_budget_preview"
  | "group_room_snapshot"
  | "group_room_post"
  | "group_room_decide"
  | "group_room_strike_decision"
  | "group_room_gate_resolve"
  | "code_graph_snapshot";

export interface WorkbenchRpcRequest<T = Record<string, unknown>> {
  action: WorkbenchRpcMethod;
  arguments?: T;
}

export interface TokenBudgetSummary {
  model: string;
  usedTokens: number;
  maxTokens: number;
  savedTokens: number;
  compressionRatio: number;
}
