import json
from pathlib import Path
import unittest
from collections import Counter
from query import ROOT, search
from tile_pipeline import plan_tiles
from terrain_grid import at
from query_graph import connections, road_path
from validate import validate
from import_observations import read


class FullMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache=ROOT/'observations/full-map'
        cls.plan=read(cls.cache/'plan.json');cls.report=read(cls.cache/'reconciliation.json');cls.graph=read(ROOT/'knowledge-graph.json');cls.terrain=read(cls.cache/'terrain-grid.json')

    def test_entire_image_reviewed_with_overlap(self):
        self.assertEqual(self.plan,plan_tiles(10200,6600,2400,2100,450))
        self.assertEqual(self.report['reviewed_count'],20)
        self.assertTrue(self.report['reviewed_entire_frame']);self.assertFalse(self.report['missing_tiles'])
        self.assertEqual({t['tile_id'] for t in self.report['tiles']},{t['tile_id'] for t in self.plan['tiles']})

    def test_observations_reconciled_without_hidden_conflict(self):
        self.assertEqual(self.report['raw_observations'],302)
        self.assertEqual(len(self.report['matches']),302)
        self.assertFalse(self.report['conflicts'])
        self.assertEqual(self.report['total_features'],216)
        self.assertGreater(len(self.report['point_refinements']),0)

    def test_existing_custom_note_pins_and_identities_preserved(self):
        f=search(ROOT,'Neverwinter')['results'][0]
        self.assertEqual(f['geometry']['coordinates'],[4066.2175452132415,5240.578277699168]);self.assertTrue(f['note_path'].endswith('Neverwinter.md'))
        self.assertEqual(search(ROOT,'Phandalin')['results'][0]['geometry']['coordinates'],[4335.625228845316,4927.639332850296])
        names={n['name'] for n in self.graph['nodes']};self.assertIn('The Frozen Forest',names);self.assertIn('Turmish',names);self.assertIn('Trackless Sea',names)
        self.assertEqual(validate(ROOT,ROOT/'../../..'),[])

    def test_geometry_review_and_overlap_reconciliation(self):
        self.assertEqual(self.graph['geometry_reviewed_tile_count'],20)
        self.assertFalse(self.graph['unresolved_geometry_observations'])
        self.assertEqual(self.graph['counts']['river_traces'],8)
        self.assertEqual(self.graph['counts']['area_envelopes'],82)
        nodes={n['id']:n for n in self.graph['nodes']}
        known_tile_ids={t['tile_id'] for t in self.plan['tiles']}
        for o in self.graph['geometry_observations']:
            self.assertIn(o['feature_id'],nodes)
            self.assertIn(o['id'],nodes[o['feature_id']]['observed_geometry_ids'])
            self.assertTrue(set(o['tile_ids'])<=known_tile_ids)
            self.assertTrue(o['partial_or_uncertain'])
            coords=o['geometry']['coordinates']
            if o['geometry']['type']=='Polygon':
                coords=coords[0];self.assertEqual(coords[0],coords[-1]);self.assertEqual(len(coords),5)
            self.assertTrue(all(0<=x<=10200 and 0<=y<=6600 for x,y in coords))
        self.assertEqual(sum(len(o['source_observation_ids'])-1 for o in self.graph['geometry_observations']),10)
        self.assertEqual(len([o for o in self.graph['geometry_observations'] if o['name']=='Winding Water']),1)

    def test_graph_connection_endpoints_and_distance(self):
        ids={n['id'] for n in self.graph['nodes']};self.assertEqual(len(ids),len(self.graph['nodes']))
        self.assertFalse(self.graph['unresolved_relations'])
        for e in self.graph['edges']:
            self.assertIn(e['source'],ids);self.assertIn(e['target'],ids)
            if 'via' in e:self.assertIn(e['via'],ids)
            if 'travel_verified' in e:self.assertFalse(e['travel_verified'])
        self.assertTrue(any(e['type']=='observed-road-association' for e in connections(self.graph,'neverwinter')))
        self.assertTrue(road_path(self.graph,'road-node-luskan-junction','road-node-dragonspear-junction')['connected'])
        self.assertFalse(road_path(self.graph,'road-node-luskan-junction','road-node-amn-crossroads')['connected'])

    def test_terrain_grid_dimensions_and_samples(self):
        t=self.terrain;self.assertEqual(len(t['cells']),66);self.assertEqual(len(t['strength']),66)
        self.assertTrue(all(len(row)==102 for row in t['cells']+t['strength']))
        self.assertTrue(set(''.join(t['cells']))<=set(t['legend']))
        self.assertEqual(at(t,1500,4400)['class'],'water-like')
        self.assertEqual(at(t,5000,6500)['row'],0)
        self.assertEqual(at(t,0,0)['row'],65)
        with self.assertRaises(ValueError):at(t,10200,1)

    def test_overlay_embeds_exact_current_graph_and_map_path(self):
        s=(ROOT/'overlay.html').read_text();payload=s.split('<script type="application/json" id="data">')[1].split('</script>')[0];d=json.loads(payload)
        self.assertEqual(d['graph'],self.graph);self.assertEqual(len(d['results']),216);self.assertEqual(len(d['review']['tiles']),20)
        self.assertIn('../../images/Maps/Sword-Coast-Map_MedRes-min.jpg',s)
        self.assertTrue((ROOT/'../../images/Maps/Sword-Coast-Map_MedRes-min.jpg').is_file())

if __name__=='__main__':unittest.main()
