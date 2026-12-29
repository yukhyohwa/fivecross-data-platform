import Icon from '../layout/Icon';

const illustratedGames = new Set([
  'bleach', 'captain_tsubasa', 'crayon_shinchan', 'jump_assemble', 'kochikame', 'kurokos_basketball',
  'new_three_kingdoms', 'saint_seiya2', 'saint_seiya3', 'slam_dunk', 'street_rivals',
]);

export default function ProjectAvatar({game, compact=false}:{game:string; compact?:boolean}) {
  const size = compact ? 28 : 48;
  return <span className={`project-avatar${game==='bleach'?' project-avatar-bleach':''}${compact?' project-avatar-mini':''}`} aria-hidden="true">
    {illustratedGames.has(game)
      ? <img src={`/project-icons/${game}.webp`} alt="" width={size} height={size} decoding="async"/>
      : <Icon name={game==='__tracking_validation__'?'context':'assets'} size={compact?15:21}/>}
  </span>;
}
