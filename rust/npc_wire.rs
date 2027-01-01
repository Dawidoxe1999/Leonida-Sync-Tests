//! Offline design test using the FasterMP object and legacy message types.
//! No assigned feature bit, registered packet, engine call or damage writer.
//! Run *after* normal server checks (rate limit, live actor, relevant observer).
use larp_net::proto::{NetObject, ObjectKind, ServerMsg};
use std::time::{Duration, Instant};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Npc {
    id: u32,
    owner: u32,
    epoch: u32,
    // Requires an authoritative lifetime token separate from ownership.
    // The checked revision does not provide this for general NPCs.
    birth: u64,
}
impl Npc {
    fn stamp(o: &NetObject, birth: u64) -> Option<Self> {
        (o.id != 0 && birth != 0 && o.kind == ObjectKind::Ped).then_some(Self {
            id: o.id,
            owner: o.owner,
            epoch: o.owner_epoch,
            birth,
        })
    }
}
#[derive(Clone, Copy, Debug)]
struct Cue {
    from: u32,
    session: u64,
    sequence: u32,
    zone: u32,
    npc: Npc,
}
impl Cue {
    // Payload only. No raw Guid or damage field. Sender/zone/session
    // are assigned by the relay. The framing is deliberately left open.
    fn payload(self) -> [u8; 40] {
        let mut b = [0; 40];
        for (i, key) in [
            self.from,
            self.sequence,
            self.zone,
            self.npc.id,
            self.npc.owner,
            self.npc.epoch,
        ]
        .iter()
        .enumerate()
        {
            b[i * 4..(i + 1) * 4].copy_from_slice(&key.to_le_bytes());
        }
        b[24..32].copy_from_slice(&self.session.to_le_bytes());
        b[32..40].copy_from_slice(&self.npc.birth.to_le_bytes());
        b
    }
    fn parse(b: &[u8]) -> Option<Self> {
        if b.len() != 40 {
            return None;
        }
        let get = |i: usize| u32::from_le_bytes(b[i..i + 4].try_into().unwrap());
        let c = Self {
            from: get(0),
            sequence: get(4),
            zone: get(8),
            session: u64::from_le_bytes(b[24..32].try_into().ok()?),
            npc: Npc {
                id: get(12),
                owner: get(16),
                epoch: get(20),
                birth: u64::from_le_bytes(b[32..].try_into().ok()?),
            },
        };
        (c.from != 0 && c.session != 0 && c.npc.id != 0 && c.npc.birth != 0).then_some(c)
    }
}
struct Audience {
    zone: u32,
    joined: Instant,
    eligible: bool,
    negotiated: bool,
    known: Option<Npc>,
}
#[derive(Debug, PartialEq)]
enum Out {
    Skip,
    Legacy(ServerMsg),
    Visual([u8; 40]),
}
fn route(
    c: Cue,
    observed: Instant,
    now: Instant,
    authoritative: Option<Npc>,
    peer: Audience,
) -> Out {
    // All times belong to the same relay clock. Never compare two client clocks.
    if !peer.eligible
        || peer.zone != c.zone
        || peer.joined > observed
        || observed > now
        || now.duration_since(observed) > Duration::from_millis(250)
        || authoritative != Some(c.npc)
        || c.session == 0
        || c.from == 0
    {
        return Out::Skip;
    }
    if peer.negotiated && peer.known == Some(c.npc) {
        Out::Visual(c.payload())
    } else {
        Out::Legacy(ServerMsg::Melee {
            from: c.from,
            target: None,
        })
    }
}

// Per actor's current connection. Clear on respawn or zone change.
// Receiver uses local discovery rather than creating a target on demand.
struct Observer {
    actor: u32,
    session: u64,
    zone: u32,
    last: Option<u32>,
}
impl Observer {
    fn resolve(&mut self, bytes: &[u8], visible: Option<Npc>) -> Option<Npc> {
        let cue = Cue::parse(bytes)?;
        if cue.from != self.actor
            || cue.session != self.session
            || cue.zone != self.zone
            || self.last.is_some_and(|last| {
                let diff = cue.sequence.wrapping_sub(last);
                diff == 0 || diff >= 1 << 31
            })
        {
            return None;
        }
        self.last = Some(cue.sequence);
        visible.filter(|id| *id == cue.npc)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn ped() -> NetObject {
        NetObject {
            id: 7,
            owner: 3,
            owner_epoch: 4,
            model: 1,
            kind: ObjectKind::Ped,
            pos: [0.; 3],
            heading: 0.,
            tag: 10,
            paint_epoch: None,
            paint: None,
            preset: None,
            looks: None,
            auto_place: false,
            parked_source: None,
            street: None,
        }
    }
    fn case() -> (Cue, Instant, Audience, Observer) {
        let t = Instant::now();
        let npc = Npc::stamp(&ped(), 11).unwrap();
        let cue = Cue {
            from: 2,
            session: 13,
            sequence: 78,
            zone: 4,
            npc,
        };
        (
            cue,
            t,
            Audience {
                zone: 4,
                joined: t,
                eligible: true,
                negotiated: true,
                known: Some(npc),
            },
            Observer {
                actor: 2,
                session: 13,
                zone: 4,
                last: None,
            },
        )
    }
    #[test]
    fn observer_sees_one_visual_only() {
        let (c, t, p, mut v) = case();
        let Out::Visual(body) = route(c, t, t, Some(c.npc), p) else {
            panic!()
        };
        assert_eq!(v.resolve(&body, Some(c.npc)), Some(c.npc));
        assert_eq!(v.resolve(&body, Some(c.npc)), None);
    }
    #[test]
    fn legacy_recipient_never_gets_a_matching_player_id() {
        let (c, t, mut p, _) = case();
        p.negotiated = false;
        assert_eq!(
            route(c, t, t, Some(c.npc), p),
            Out::Legacy(ServerMsg::Melee {
                from: 2,
                target: None
            })
        );
    }
    #[test]
    fn stale_owner_reused_object_and_missing_clone() {
        let (c, t, p, mut v) = case();
        let fresh = Npc::stamp(&ped(), 12);
        assert_eq!(route(c, t, t, fresh, p), Out::Skip);
        assert_eq!(v.resolve(&c.payload(), fresh), None);
        let mut o = ped();
        o.owner_epoch += 1;
        let (c, t, p, mut v) = case();
        assert_eq!(route(c, t, t, Npc::stamp(&o, 11), p), Out::Skip);
        assert_eq!(v.resolve(&c.payload(), None), None);
        assert_eq!(v.resolve(&c.payload(), Some(c.npc)), None);
        o.kind = ObjectKind::Vehicle;
        assert_eq!(Npc::stamp(&o, 11), None);
        assert_eq!(Npc::stamp(&ped(), 0), None);
    }
    #[test]
    fn late_join_wrong_zone_or_old_swing() {
        let (c, t, mut p, _) = case();
        p.joined += Duration::from_millis(1);
        assert_eq!(route(c, t, p.joined, Some(c.npc), p), Out::Skip);
        let (c, t, mut p, _) = case();
        p.zone += 1;
        assert_eq!(route(c, t, t, Some(c.npc), p), Out::Skip);
        let (c, t, p, _) = case();
        assert_eq!(
            route(c, t, t + Duration::from_millis(251), Some(c.npc), p),
            Out::Skip
        );
        let (c, t, mut p, _) = case();
        p.eligible = false;
        assert_eq!(route(c, t, t, Some(c.npc), p), Out::Skip);
    }
    #[test]
    fn packet_shape_reconnect_and_sequence_wrap() {
        let (mut c, _, _, mut v) = case();
        for n in 0..40 {
            assert!(Cue::parse(&c.payload()[..n]).is_none());
        }
        assert!(Cue::parse(&[1; 41]).is_none());
        let mut other = c;
        other.session += 1;
        assert!(v.resolve(&other.payload(), Some(c.npc)).is_none());
        c.sequence = u32::MAX;
        assert!(v.resolve(&c.payload(), Some(c.npc)).is_some());
        c.sequence = 0;
        assert!(v.resolve(&c.payload(), Some(c.npc)).is_some());
        c.sequence = u32::MAX;
        assert!(v.resolve(&c.payload(), Some(c.npc)).is_none());
    }
}
