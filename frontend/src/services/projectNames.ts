const projectNames: Record<string,string> = {
  captain_tsubasa:'足球小将',
  crayon_shinchan:'蜡笔小新',
  jump_assemble:'漫画群星大集结',
  kurokos_basketball:'黑子的篮球',
  new_three_kingdoms:'新三国',
  saint_seiya2:'圣斗士星矢2',
  saint_seiya3:'圣斗士星矢3',
  slam_dunk:'灌篮高手',
  street_rivals:'街头篮球',
  kochikame:'乌龙派出所',
  bleach:'死神SOUL',
  __shared__:'跨游戏规则',
  __generic__:'通用方法论',
  __tracking_validation__:'埋点检验',
  __forecast_models__:'预测模型',
};

export const projectNameOf = (game: string) => projectNames[game] || game;
