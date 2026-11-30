function useRovynDirectory({query, rQueryParams}, search) {
  return In({
    ...rQueryParams,
    queryKey: ['rovyn-admin-directory', query, search],
    gcTime: 0,
    retry: false,
    queryFn: async ({signal}) => {
      const {data} = await af.post('/api/users/rovyn/directory', {query, search}, {signal});
      // Keep the upstream date conversions and validation for all native cells.
      const parsed = W.GetUsersCommand.ResponseSchema.parse(data).response;
      const owners = new Map(data.response.users.map(row => [row.uuid, row.rovynOwner]));
      return {...parsed, users: parsed.users.map(row => ({...row, rovynOwner: owners.get(row.uuid)}))};
    }
  });
}
function rovynOwnerCell({cell}) {
  const user = cell.row.original;
  const owner = user.rovynOwner;
  if (!owner) return (0,K.jsx)(g0,{user});
  const contacts = [...owner.telegram.map(id => 'TG ' + id), ...owner.email];
  return (0,K.jsxs)(z,{children: [
    (0,K.jsx)(g0,{user:{...user, username:owner.name || 'Аккаунт'}}),
    (0,K.jsx)(N,{c:'dimmed',size:'xs',style:{overflowWrap:'anywhere'},children:contacts.join(' · ')})
  ]});
}
