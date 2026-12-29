import {api} from './api';
import {useStore} from '../stores/useStore';

export async function openSqlTrial(reviewId:string){
  const trial=await api.get(`promotions/${reviewId}/sql-trial`);
  useStore.getState().set({
    ...trial.route,workspace:'query',mode:'sql',sql:trial.sql,selectedRun:null,
    trialSql:{reviewId:trial.review_id,title:trial.title,revision:trial.revision},
  });
}
