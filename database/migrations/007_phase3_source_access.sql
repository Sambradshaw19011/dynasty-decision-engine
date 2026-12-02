grant select (mapping_id, source_player_id, player_id, source_system, identifier_type, review_status, is_primary)
on public.bridge_player_ids to service_role;

grant select (fantasy_league_id, total_teams, roster_positions)
on public.dim_fantasy_league to service_role;

notify pgrst, 'reload schema';
