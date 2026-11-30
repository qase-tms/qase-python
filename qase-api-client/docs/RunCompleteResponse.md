# RunCompleteResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**status** | **bool** |  | [optional] 
**result** | [**RunCompleteResponseAllOfResult**](RunCompleteResponseAllOfResult.md) |  | [optional] 

## Example

```python
from qase.api_client_v1.models.run_complete_response import RunCompleteResponse

# TODO update the JSON string below
json = "{}"
# create an instance of RunCompleteResponse from a JSON string
run_complete_response_instance = RunCompleteResponse.from_json(json)
# print the JSON string representation of the object
print(RunCompleteResponse.to_json())

# convert the object into a dict
run_complete_response_dict = run_complete_response_instance.to_dict()
# create an instance of RunCompleteResponse from a dict
run_complete_response_from_dict = RunCompleteResponse.from_dict(run_complete_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


